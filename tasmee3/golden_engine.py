"""Golden Quran Tasmee Engine (v0.8.1) backend and app-side mitigations.

Engine code (c/): Unlicense (public domain).
Model weights (model.tsm): CC BY-SA 4.0 — shipped/loaded unmodified and SHA-256 verified.

App-side mitigations implemented on the Golden path:
  1. Internal 1.0 s leading silence fed automatically so the voice gate calibrates
     without requiring the user to pause before reciting.
  2. Extra / repeated word detection from heard phonemes (repeated completed ayat,
     unconsumed mid-ayah inserted words, and trailing extra words) while forgiving
     immediate single-word repetitions and self-corrections.
  3. Stall watchdog finalize + lookahead resync with a single alert beep so skipped
     or substituted ayat never leave a session stuck in `pending`/`current`.
  4. Similar-verse slip side-by-side notice via Golden's whole-mushaf phoneme locator
     (`tsm_locator`) bridged into Tasmee3's existing `SimilarVerseIndex`.
  5. Near-twin consonant swaps (ض↔ظ, ض↔د, ص↔س, ط↔ت, etc.) flagged amber in strict
     mode only; default normal and light modes preserve Golden's forgiveness.
"""

from __future__ import annotations

import array
import ctypes
import importlib.machinery
import os
import threading
import time
from ctypes import (
    POINTER,
    Structure,
    c_bool,
    c_char_p,
    c_float,
    c_int,
    c_int16,
    c_size_t,
    c_uint32,
    c_void_p,
)
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

from tasmee3.config import (
    AUDIO_SAMPLE_RATE,
    DEFAULT_UNCERTAIN_THRESHOLD,
    GOLDEN_LEAD_SILENCE_SECONDS,
    GOLDEN_WORD_SPANS_JSON,
    MODEL_SHA256,
    MODEL_SIZE_BYTES,
    PACKAGE_DIR,
    get_model_path,
)
from tasmee3.engine.compare import (
    NEAR_TWIN_PAIRS,
    ComparisonReport,
    WordDiff,
    _compute_score,
)
from tasmee3.engine.diacritics import DiacriticDiff
from tasmee3.engine.normalize import ReferenceWord, tokenize_reference_ayat
from tasmee3.engine.similar_verse import SimilarVerseIndex
from tasmee3.model_manager import ModelChecksumError, compute_sha256
from tasmee3.quran_text import Ayah

RATE = AUDIO_SAMPLE_RATE
CHUNK_SAMPLES = RATE // 10  # 100 ms chunks required by Golden's take/settle rules
SETTLE_CHUNKS = 4
LEAD_SILENCE_SAMPLES = int(round(GOLDEN_LEAD_SILENCE_SECONDS * RATE))

# Golden C enum constants (c/include/tasmee.h)
_TSM_OUTCOME_GRADED = 2
_TSM_GRADE_CORRECT = 0
_TSM_GRADE_HARAKAT = 1
_TSM_GRADE_MADD = 2
_TSM_GRADE_WRONG = 3
_TSM_GRADE_SKIPPED = 4
_TSM_GRADE_PENDING = 5

_TSM_WORD_PENDING = 0
_TSM_WORD_CURRENT = 1
_TSM_WORD_CORRECT = 2
_TSM_WORD_HARAKAT = 3
_TSM_WORD_WRONG = 4

_TSM_LOCATE_FOUND = 0

_STATUS_NAMES = ("pending", "current", "correct", "harakat", "wrong")
_REASON_NAMES = (None, "vowel", "madd", "ghunnah", "qalqalah")
_EVENT_KINDS = ("partial", "final", "level", "error")

_TSM_HEAD_HEARD = "\u06df"

# Honest Arabic labels for Golden's harakat/tajweed-hint reasons (always explicitly "احتمال").
HARAKAT_REASON_NOTES_AR: dict[str, str] = {
    "vowel": "احتمال خطأ في الحركة (التشكيل) — راجع النطق",
    "madd": "احتمال تقصير أو ترك مد — راجع النطق",
    "ghunnah": "احتمال نقص في الغنة — راجع النطق",
    "qalqalah": "احتمال ترك القلقلة عند الوقف — راجع النطق",
}

HARAKAT_REASON_SHORT_AR: dict[str, tuple[str, str]] = {
    "vowel": ("حركة الكلمة", "حركة مختلفة"),
    "madd": ("مد كامل", "مد ناقص أو محذوف"),
    "ghunnah": ("غنة ظاهرة", "غنة ناقصة"),
    "qalqalah": ("قلقلة عند الوقف", "بدون قلقلة"),
}

_NEAR_TWIN_SET: frozenset[tuple[str, str]] = frozenset(
    pair for a, b in NEAR_TWIN_PAIRS for pair in ((a, b), (b, a))
)

# Isti'adha skeleton prefixes in Golden phoneme script (for forgiveness in extra-word check)
_ISTIADHA_SKEL = "ءعذبلهمنشطنرجم"
_BASMALA_SKEL = "بسملهرحمنرحم"


# ---- C struct mirrors -------------------------------------------------------------------------

_cp_p = POINTER(c_uint32)


class _Buf(Structure):
    _fields_ = [("p", _cp_p), ("n", c_int), ("cap", c_int)]


class _Event(Structure):
    _fields_ = [
        ("kind", c_int),
        ("text", _cp_p),
        ("n", c_int),
        ("level", c_float),
        ("speech", c_bool),
        ("reason", c_char_p),
    ]


class _Span(Structure):
    _fields_ = [
        ("phonemes", _cp_p),
        ("n", c_int),
        ("cuts", POINTER(c_int)),
        ("n_cuts", c_int),
    ]


class _Word(Structure):
    _fields_ = [
        ("status", c_int),
        ("reason", c_int),
        ("excluded", c_bool),
        ("ta_end", c_bool),
        ("spoken", _cp_p),
        ("spoken_len", c_int),
    ]


class _Ayah(Structure):
    _fields_ = [
        ("number", c_int),
        ("complete", c_bool),
        ("words", POINTER(_Word)),
        ("n_words", c_int),
    ]


class _Session(Structure):
    _fields_ = [("ayahs", POINTER(_Ayah)), ("n", c_int)]


class _WordRef(Structure):
    _fields_ = [("ayah_idx", c_int), ("word_idx", c_int)]


class _WordResult(Structure):
    _fields_ = [
        ("word_index", c_int),
        ("grade", c_int),
        ("reason", c_int),
        ("exp_from", c_int),
        ("exp_to", c_int),
        ("heard_from", c_int),
        ("heard_to", c_int),
        ("end_heard", c_bool),
        ("replaced", c_bool),
    ]


class _AyahResult(Structure):
    _fields_ = [
        ("cursor", c_int),
        ("words", POINTER(_WordResult)),
        ("n_words", c_int),
        ("matched", c_int),
        ("heard_length", c_int),
        ("span_length", c_int),
        ("remainder_length", c_int),
        ("prefix_length", c_int),
        ("repeated", c_int),
        ("expected", _cp_p),
        ("expected_len", c_int),
        ("heard", _cp_p),
        ("heard_len", c_int),
        ("remainder_start", c_int),
    ]


class _Skel(Structure):
    _fields_ = [("s", _cp_p), ("idx", POINTER(c_int)), ("n", c_int)]


class _LocateResult(Structure):
    _fields_ = [
        ("kind", c_int),
        ("sura", c_int),
        ("ayah", c_int),
        ("word", c_int),
        ("heard_start", c_int),
    ]


_session_p = POINTER(_Session)
_ayah_result_p = POINTER(_AyahResult)


def _to_cps(text: str) -> tuple[Any, int]:
    n = len(text)
    arr = (c_uint32 * max(n, 1))(*map(ord, text))
    return arr, n


def _from_cps(ptr: Any, n: int) -> str:
    return "".join(map(chr, ptr[:n])) if n > 0 and ptr else ""


def _clean_phonemes(text: str) -> str:
    """Strip TSM_HEAD_HEARD and whitespace from Golden phoneme text."""
    return "".join(ch for ch in text if not ch.isspace() and ch != _TSM_HEAD_HEARD)


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    prev = list(range(lb + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * lb
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[lb]


def _align_skeletons(exp_skel: str, heard_skel: str) -> list[tuple[int, str, str]]:
    """Return aligned consonant substitution pairs `(exp_pos, exp_ch, heard_ch)`."""
    m, n = len(exp_skel), len(heard_skel)
    if m == 0 or n == 0:
        return []
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j
    for i in range(1, m + 1):
        ei = exp_skel[i - 1]
        for j in range(1, n + 1):
            cost = 0 if ei == heard_skel[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j - 1] + cost, dp[i - 1][j] + 1, dp[i][j - 1] + 1)
    subs: list[tuple[int, str, str]] = []
    i, j = m, n
    while i > 0 and j > 0:
        cost = 0 if exp_skel[i - 1] == heard_skel[j - 1] else 1
        if dp[i][j] == dp[i - 1][j - 1] + cost:
            if cost == 1:
                subs.append((i - 1, exp_skel[i - 1], heard_skel[j - 1]))
            i -= 1
            j -= 1
        elif dp[i][j] == dp[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    subs.reverse()
    return subs


def _skeleton_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    dist = _levenshtein(a, b)
    return max(0.0, 1.0 - dist / float(max(len(a), len(b))))


# ---- Native C bindings singleton --------------------------------------------------------------


@dataclass(frozen=True)
class MatchedWordDetail:
    word_index: int
    grade: int
    reason: Optional[str]
    exp_phonemes: str
    heard_phonemes: str
    heard_from: int
    heard_to: int
    end_heard: bool
    replaced: bool


@dataclass(frozen=True)
class MatcherGradeDetail:
    cursor: int
    matched: int
    heard_length: int
    span_length: int
    remainder_length: int
    prefix_length: int
    repeated: int
    remainder_start: int
    expected: str
    heard: str
    anchored: bool
    finished: bool
    words: tuple[MatchedWordDetail, ...]


class GoldenNative:
    """Thread-safe ctypes wrapper around Golden Quran's C library (libtasmee)."""

    def __init__(self) -> None:
        self._lib = self._load_cdll()
        self._bind_signatures()
        self._table: Optional[c_void_p] = None
        self._locator: Optional[c_void_p] = None
        self._table_lock = threading.Lock()
        self._locator_lock = threading.Lock()

    @staticmethod
    def _load_cdll() -> ctypes.CDLL:
        env_lib = os.environ.get("TASMEE_LIBRARY")
        if env_lib and os.path.exists(env_lib):
            return ctypes.CDLL(env_lib)
        # Prefer installed `tasmee` wheel's native library (precompiled for Linux/macOS/Windows)
        try:
            import tasmee  # type: ignore[import-untyped]

            if hasattr(tasmee, "_lib") and tasmee._lib is not None:
                return tasmee._lib
        except Exception:  # noqa: BLE001
            pass
        # Fallback to locally compiled shared library under tasmee3/golden/
        golden_dir = PACKAGE_DIR / "golden"
        candidates = [golden_dir / "_native.so", golden_dir / "_native.dylib", golden_dir / "_native.dll"]
        for suffix in importlib.machinery.EXTENSION_SUFFIXES:
            candidates.append(golden_dir / f"_native{suffix}")
        for path in candidates:
            if path.exists():
                return ctypes.CDLL(str(path))
        raise ImportError(
            "Golden Tasmee native library not found. Install `tasmee==0.8.1` or build `tasmee3/golden/_native.so`."
        )

    def _sig(self, name: str, restype: Any, *argtypes: Any) -> None:
        fn = getattr(self._lib, name)
        fn.restype = restype
        fn.argtypes = list(argtypes)

    def _bind_signatures(self) -> None:
        self._sig("tsm_version", c_char_p)
        self._sig("tsm_kernels", c_char_p)
        self._sig("tsm_model_load", c_void_p, c_char_p, POINTER(c_char_p))
        self._sig("tsm_model_free", None, c_void_p)
        self._sig("tsm_engine_new", c_void_p, c_void_p)
        self._sig("tsm_engine_free", None, c_void_p)
        self._sig("tsm_engine_feed", None, c_void_p, POINTER(c_float), c_size_t)
        self._sig("tsm_engine_end", None, c_void_p)
        self._sig("tsm_engine_reset_ayah", None, c_void_p)
        self._sig("tsm_engine_expect", None, c_void_p, POINTER(_Span), c_int)
        self._sig("tsm_engine_poll", c_bool, c_void_p, POINTER(_Event))
        self._sig("tsm_policy_pcm16_to_float", None, POINTER(c_int16), c_int, POINTER(c_float))
        self._sig("tsm_table_parse", c_void_p, c_char_p, c_size_t)
        self._sig("tsm_table_get", c_bool, c_void_p, c_int, c_int, POINTER(_Span))
        self._sig("tsm_text_readable", None, _cp_p, c_int, POINTER(_Buf))
        self._sig("tsm_text_ends_in_ta_marbuta", c_bool, _cp_p, c_int)
        self._sig("tsm_buf_free", None, POINTER(_Buf))
        self._sig("tsm_session_of", _session_p, c_void_p, c_void_p, c_int, c_int, c_int)
        self._sig("tsm_session_copy", _session_p, _session_p)
        self._sig("tsm_session_free", None, _session_p)
        self._sig("tsm_session_all_complete", c_bool, _session_p)
        self._sig("tsm_session_current_ayah_index", c_int, _session_p)
        self._sig("tsm_session_mark", None, _session_p, _WordRef, _cp_p, c_int, c_int)
        self._sig("tsm_session_exclude", None, _session_p, _WordRef)
        self._sig("tsm_session_advance_cursor_after", None, _session_p, _WordRef)
        self._sig("tsm_session_seed_cursor", None, _session_p, c_int)
        self._sig("tsm_session_complete_crossed_ayahs", None, _session_p, c_int, c_int)
        self._sig("tsm_lane_new", c_void_p, c_void_p, c_void_p)
        self._sig("tsm_lane_free", None, c_void_p)
        self._sig("tsm_lane_reset", None, c_void_p)
        self._sig("tsm_lane_judge", c_int, c_void_p, _session_p, c_int, _cp_p, c_int, c_bool, c_bool)
        self._sig(
            "tsm_matcher_grade",
            _ayah_result_p,
            _cp_p,
            c_int,
            POINTER(c_int),
            c_int,
            _cp_p,
            c_int,
            c_bool,
            _cp_p,
            c_int,
        )
        self._sig("tsm_ayah_result_free", None, _ayah_result_p)
        self._sig("tsm_result_anchored", c_bool, _ayah_result_p)
        self._sig("tsm_result_finished", c_bool, _ayah_result_p)
        self._sig("tsm_skeleton", _Skel, _cp_p, c_int)
        self._sig("tsm_skel_free", None, POINTER(_Skel))
        self._sig("tsm_locator_from_table", c_void_p, c_void_p)
        self._sig("tsm_locator_free", None, c_void_p)
        self._sig("tsm_locator_locate", _LocateResult, c_void_p, _cp_p, c_int)
        self._table_spans_fn = ctypes.cast(self._lib.tsm_table_spans, c_void_p)

    @property
    def version(self) -> str:
        return (self._lib.tsm_version() or b"").decode("utf-8", "replace")

    @property
    def kernels(self) -> str:
        return (self._lib.tsm_kernels() or b"").decode("utf-8", "replace")

    def _find_word_spans_path(self) -> Path:
        if GOLDEN_WORD_SPANS_JSON.exists():
            return GOLDEN_WORD_SPANS_JSON
        try:
            import tasmee  # type: ignore[import-untyped]

            p = Path(tasmee._data("word_spans.json", "Sources", "TasmeeEngine", "Resources", "tasmee"))
            if p.exists():
                return p
        except Exception:  # noqa: BLE001
            pass
        raise FileNotFoundError("word_spans.json not found for Golden Tasmee engine.")

    def table(self) -> c_void_p:
        if self._table is None:
            with self._table_lock:
                if self._table is None:
                    raw = self._find_word_spans_path().read_bytes()
                    handle = self._lib.tsm_table_parse(raw, len(raw))
                    if not handle:
                        raise ValueError("word_spans.json is damaged or unreadable.")
                    self._table = handle
        return self._table

    def locator(self) -> c_void_p:
        if self._locator is None:
            with self._locator_lock:
                if self._locator is None:
                    loc = self._lib.tsm_locator_from_table(self.table())
                    if not loc:
                        raise RuntimeError("Failed to initialize Golden whole-mushaf locator.")
                    self._locator = loc
        return self._locator

    def load_model(self, model_path: Path) -> c_void_p:
        if not model_path.exists():
            raise FileNotFoundError(
                f"Golden Tasmee model not found at {model_path}. Download the model first."
            )
        if model_path.stat().st_size == MODEL_SIZE_BYTES:
            actual_hash = compute_sha256(model_path)
            if actual_hash != MODEL_SHA256:
                model_path.unlink(missing_ok=True)
                raise ModelChecksumError(
                    "فشل التحقق من سلامة ملف النموذج (SHA-256). يرجى إعادة تحميل النموذج."
                )
        err = c_char_p()
        handle = self._lib.tsm_model_load(os.fsencode(str(model_path)), ctypes.byref(err))
        if not handle:
            msg = err.value.decode("utf-8", "replace") if err.value else "failed to load model.tsm"
            raise ValueError(f"{model_path}: {msg}")
        return handle

    def free_model(self, handle: c_void_p) -> None:
        if handle:
            self._lib.tsm_model_free(handle)

    def span(self, surah: int, ayah: int) -> Optional[tuple[str, list[int]]]:
        sp = _Span()
        if not self._lib.tsm_table_get(self.table(), surah, ayah, ctypes.byref(sp)):
            return None
        return _from_cps(sp.phonemes, sp.n), list(sp.cuts[: sp.n_cuts])

    def readable(self, phonemes: str) -> str:
        if not phonemes:
            return ""
        buf = _Buf()
        cps, n = _to_cps(phonemes)
        self._lib.tsm_text_readable(cps, n, ctypes.byref(buf))
        try:
            return _from_cps(buf.p, buf.n)
        finally:
            self._lib.tsm_buf_free(ctypes.byref(buf))

    def ends_in_ta_marbuta(self, mushaf_word: str) -> bool:
        if not mushaf_word:
            return False
        cps, n = _to_cps(mushaf_word)
        return bool(self._lib.tsm_text_ends_in_ta_marbuta(cps, n))

    def skeleton(self, phonemes: str) -> str:
        if not phonemes:
            return ""
        cps, n = _to_cps(phonemes)
        sk = self._lib.tsm_skeleton(cps, n)
        try:
            return _from_cps(sk.s, sk.n)
        finally:
            self._lib.tsm_skel_free(ctypes.byref(sk))

    def matcher_grade(
        self,
        expected_phonemes: str,
        cuts: list[int],
        heard_phonemes: str,
        *,
        complete: bool = True,
        before: str = "",
    ) -> MatcherGradeDetail:
        e_cps, e_n = _to_cps(expected_phonemes)
        c_arr = (c_int * max(len(cuts), 1))(*cuts)
        h_cps, h_n = _to_cps(heard_phonemes)
        b_cps, b_n = _to_cps(before)
        res_p = self._lib.tsm_matcher_grade(
            e_cps, e_n, c_arr, len(cuts), h_cps, h_n, complete, b_cps, b_n
        )
        try:
            r = res_p.contents
            exp_str = _from_cps(r.expected, r.expected_len)
            heard_str = _from_cps(r.heard, r.heard_len)
            words: list[MatchedWordDetail] = []
            for i in range(r.n_words):
                w = r.words[i]
                words.append(
                    MatchedWordDetail(
                        word_index=w.word_index,
                        grade=w.grade,
                        reason=_REASON_NAMES[w.reason] if 0 <= w.reason < len(_REASON_NAMES) else None,
                        exp_phonemes=exp_str[w.exp_from : w.exp_to],
                        heard_phonemes=heard_str[w.heard_from : w.heard_to],
                        heard_from=w.heard_from,
                        heard_to=w.heard_to,
                        end_heard=bool(w.end_heard),
                        replaced=bool(w.replaced),
                    )
                )
            return MatcherGradeDetail(
                cursor=r.cursor,
                matched=r.matched,
                heard_length=r.heard_length,
                span_length=r.span_length,
                remainder_length=r.remainder_length,
                prefix_length=r.prefix_length,
                repeated=r.repeated,
                remainder_start=r.remainder_start,
                expected=exp_str,
                heard=heard_str,
                anchored=bool(self._lib.tsm_result_anchored(res_p)),
                finished=bool(self._lib.tsm_result_finished(res_p)),
                words=tuple(words),
            )
        finally:
            self._lib.tsm_ayah_result_free(res_p)

    def locate(self, heard_phonemes: str) -> Optional[dict[str, int]]:
        cleaned = _clean_phonemes(heard_phonemes)
        if not cleaned:
            return None
        cps, n = _to_cps(cleaned)
        loc_handle = self.locator()
        with self._locator_lock:
            lr = self._lib.tsm_locator_locate(loc_handle, cps, n)
        if lr.kind == _TSM_LOCATE_FOUND and lr.sura >= 1 and lr.ayah >= 1:
            return {
                "kind": int(lr.kind),
                "surah": int(lr.sura),
                "ayah": int(lr.ayah),
                "word": int(lr.word),
                "heard_start": int(lr.heard_start),
            }
        return None


_native_singleton: Optional[GoldenNative] = None
_native_lock = threading.Lock()


def get_golden_native() -> GoldenNative:
    global _native_singleton
    if _native_singleton is None:
        with _native_lock:
            if _native_singleton is None:
                _native_singleton = GoldenNative()
    return _native_singleton


# ---- Near-twin detection helper (strict mode only) --------------------------------------------


def find_golden_near_twin_swaps(
    native: GoldenNative,
    expected_phonemes: str,
    heard_phonemes: str,
    *,
    is_ta_marbuta_end: bool = False,
) -> list[tuple[int, str, str]]:
    """Return `(pos, expected_letter, heard_letter)` near-twin swaps between expected and heard."""
    if not expected_phonemes or not heard_phonemes:
        return []
    exp_skel = native.skeleton(expected_phonemes)
    heard_skel = native.skeleton(heard_phonemes)
    if not exp_skel or not heard_skel or exp_skel == heard_skel:
        return []
    swaps: list[tuple[int, str, str]] = []
    for pos, e_ch, h_ch in _align_skeletons(exp_skel, heard_skel):
        if (e_ch, h_ch) not in _NEAR_TWIN_SET:
            continue
        # Ignore word-final ta marbuta pause rule (ه <-> ت)
        if pos == len(exp_skel) - 1 and {e_ch, h_ch} == {"ه", "ت"}:
            continue
        if is_ta_marbuta_end and pos == len(exp_skel) - 1 and h_ch in ("ه", "ت"):
            continue
        swaps.append((pos, e_ch, h_ch))
    return swaps


def _harakat_note_and_diffs(reason: Optional[str], expected_word: str) -> tuple[str, tuple[DiacriticDiff, ...]]:
    r = reason if reason in HARAKAT_REASON_NOTES_AR else "vowel"
    note = HARAKAT_REASON_NOTES_AR[r]
    exp_lbl, act_lbl = HARAKAT_REASON_SHORT_AR[r]
    # Keep a single honest DiacriticDiff so existing UI notes/detail bar render clearly
    diff = DiacriticDiff(
        letter=expected_word[:1] if expected_word else "ـ",
        position=0,
        expected_mark=r,
        actual_mark=r,
        expected_label_ar=exp_lbl,
        actual_label_ar=act_lbl,
        certainty="possible",
    )
    return note, (diff,)


def _near_twin_note_and_diffs(
    swaps: list[tuple[int, str, str]],
) -> tuple[str, tuple[DiacriticDiff, ...]]:
    pairs_str = "، ".join(f"{e} ↔ {h}" for _, e, h in swaps)
    note = f"احتمال خلط حرف متقارب المخرج ({pairs_str}) — راجع النطق"
    diffs = tuple(
        DiacriticDiff(
            letter=e,
            position=pos,
            expected_mark=e,
            actual_mark=h,
            expected_label_ar=f"حرف «{e}»",
            actual_label_ar=f"حرف «{h}»",
            certainty="possible",
        )
        for pos, e, h in swaps
    )
    return note, diffs


# ---- Golden Passage Grader with all 5 mitigations ---------------------------------------------


@dataclass
class GoldenExtraRecord:
    before_slot_index: int
    text: str
    ayah: int
    key: str


@dataclass
class GoldenWordState:
    ayah: int
    golden_index: int
    status: str  # "pending" | "current" | "correct" | "harakat" | "wrong"
    reason: Optional[str] = None
    heard: str = ""
    near_twin_swaps: list[tuple[int, str, str]] = field(default_factory=list)
    excluded: bool = False
    forced_missing: bool = False
    self_corrected: bool = False


class GoldenMitigatedSession:
    """Core Golden Quran grading session with all 5 app-side mitigations.

    Drives either real 16 kHz mono audio (`feed_audio` + `end_audio`) OR phoneme
    transcripts (`hear_phonemes`, for fast deterministic unit/scripted tests).
    """

    def __init__(
        self,
        *,
        native: GoldenNative,
        model_handle: Optional[c_void_p],
        ayat: list[Ayah],
        mode: str = "normal",
        start_word_offset: int = 0,
        stall_timeout_s: float = 4.5,
        model_loader: Optional[Any] = None,
        alert_sensitivity: str = "normal",
    ) -> None:
        if mode not in ("light", "normal", "strict"):
            raise ValueError("mode must be 'light', 'normal', or 'strict'.")
        if not ayat:
            raise ValueError("At least one Ayah is required.")

        self._native = native
        self._lib = native._lib
        self._model_handle = model_handle
        self._model_loader = model_loader
        self.ayat = list(ayat)
        self.surah = ayat[0].surah
        self.start_ayah = ayat[0].ayah
        self.end_ayah = ayat[-1].ayah
        self.mode = mode
        self.alert_sensitivity = str(alert_sensitivity or "normal").strip().lower()
        self.start_word_offset = max(0, int(start_word_offset))
        self.stall_timeout_s = max(1.0, float(stall_timeout_s))

        all_refs: list[ReferenceWord] = tokenize_reference_ayat(ayat)
        if 0 < self.start_word_offset < len(all_refs):
            self.ref_words = all_refs[self.start_word_offset :]
        else:
            self.ref_words = all_refs
        self.all_ref_words = all_refs
        self.expected_text = " ".join(w.text for w in self.ref_words)

        # Preload Golden spans for every ayah in passage
        self._spans: list[tuple[int, str, list[int]]] = []
        for ay in self.ayat:
            sp = native.span(self.surah, ay.ayah)
            if sp is not None:
                self._spans.append((ay.ayah, sp[0], sp[1]))

        # Create native Golden session + lane
        self._committed = self._lib.tsm_session_of(
            native._table_spans_fn,
            native.table(),
            self.surah,
            self.start_ayah,
            self.end_ayah,
        )
        if not self._committed:
            raise ValueError(f"Golden span table has no entries for {self.surah}:{self.start_ayah}-{self.end_ayah}.")
        self._lane = self._lib.tsm_lane_new(native._table_spans_fn, native.table())
        self._engine: Optional[c_void_p] = None
        self._finish_session: Optional[Any] = None

        # Mark ta_end on last word of each ayah (matches Golden Checker)
        self._ayah_last_is_ta: list[bool] = []
        for a_idx, ay in enumerate(self.ayat):
            if a_idx >= self._committed.contents.n:
                break
            ay_tokens = tokenize_reference_ayat([ay])
            last_text = ay_tokens[-1].text if ay_tokens else ""
            is_ta = native.ends_in_ta_marbuta(last_text)
            self._ayah_last_is_ta.append(is_ta)
            c_ay = self._committed.contents.ayahs[a_idx]
            if c_ay.n_words > 0:
                c_ay.words[c_ay.n_words - 1].ta_end = is_ta

        # Exclude leading words before start_word_offset (for Mistakes Drill mode)
        self._excluded_golden_count = 0
        if self.start_word_offset > 0:
            rem = self.start_word_offset
            for a_idx in range(self._committed.contents.n):
                c_ay = self._committed.contents.ayahs[a_idx]
                for w_idx in range(c_ay.n_words):
                    if rem <= 0:
                        break
                    self._lib.tsm_session_exclude(self._committed, _WordRef(a_idx, w_idx))
                    self._excluded_golden_count += 1
                    rem -= 1
                if rem <= 0:
                    break

        self._shown_words: list[list[GoldenWordState]] = self._snapshot_session(self._committed)
        self.done: bool = False
        self._ending: bool = False
        self._lead_fed: bool = False
        self._leftover = array.array("f")
        self._pending_partial: str = ""
        self._settle: int = -1
        self._last_reset: int = 0
        self._expecting_ayah: int = -1
        self.error: Optional[str] = None
        self.level: float = 0.0
        self.speech: bool = False

        # Mitigation tracking
        self.all_finals: list[str] = []
        self.all_readable_finals: list[str] = []
        self.extras: list[GoldenExtraRecord] = []
        self._extra_keys: set[str] = set()
        self._near_twin_map: dict[tuple[int, int], list[tuple[int, str, str]]] = {}
        self._forced_status: dict[tuple[int, int], tuple[str, str]] = {}  # (a_idx, w_idx) -> ("missing"|"substituted", heard)
        self._ever_errored: set[tuple[int, int]] = set()
        self._self_corrected: set[tuple[int, int]] = set()
        self._unconsumed_finals_by_ayah: dict[int, list[str]] = {}
        self._skipped_by_user: set[tuple[int, int]] = set()
        self._hinted: set[tuple[int, int]] = set()
        self._last_progress_audio_s: float = 0.0
        self._total_audio_s: float = 0.0
        self._speech_seen: bool = False
        self._last_progress_wall: float = time.monotonic()
        self._stalled_resync_count: int = 0
        self.red_decisions: list[dict[str, Any]] = []

        # Precompute Tanzil slot index mapping per (ayah_idx, golden_word_idx)
        self._ayah_tanzil_offsets: list[tuple[int, int]] = []  # (start_slot, tanzil_word_count)
        cursor_t = 0
        for ay in self.ayat:
            t_cnt = len(tokenize_reference_ayat([ay]))
            self._ayah_tanzil_offsets.append((cursor_t, t_cnt))
            cursor_t += t_cnt

    def close(self) -> None:
        if getattr(self, "_engine", None):
            self._lib.tsm_engine_free(self._engine)
            self._engine = None
        if getattr(self, "_finish_session", None):
            self._lib.tsm_session_free(self._finish_session)
            self._finish_session = None
        if getattr(self, "_committed", None):
            self._lib.tsm_session_free(self._committed)
            self._committed = None
        if getattr(self, "_lane", None):
            self._lib.tsm_lane_free(self._lane)
            self._lane = None

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:  # noqa: BLE001
            pass

    # ---- Snapshot & progress helpers ----------------------------------------------------------

    def _snapshot_session(self, sess_p: Any) -> list[list[GoldenWordState]]:
        out: list[list[GoldenWordState]] = []
        sess = sess_p.contents
        for a_idx in range(sess.n):
            c_ay = sess.ayahs[a_idx]
            ay_words: list[GoldenWordState] = []
            for w_idx in range(c_ay.n_words):
                cw = c_ay.words[w_idx]
                st = _STATUS_NAMES[cw.status] if 0 <= cw.status < len(_STATUS_NAMES) else "pending"
                rsn = _REASON_NAMES[cw.reason] if cw.status == _TSM_WORD_HARAKAT and 0 <= cw.reason < len(_REASON_NAMES) else None
                heard = _from_cps(cw.spoken, cw.spoken_len)
                ay_words.append(
                    GoldenWordState(
                        ayah=c_ay.number,
                        golden_index=w_idx,
                        status=st,
                        reason=rsn,
                        heard=heard,
                        excluded=bool(cw.excluded),
                    )
                )
            out.append(ay_words)
        return out

    def _count_judged(self, sess_p: Any) -> int:
        sess = sess_p.contents
        cnt = 0
        for a_idx in range(sess.n):
            c_ay = sess.ayahs[a_idx]
            for w_idx in range(c_ay.n_words):
                if c_ay.words[w_idx].status in (_TSM_WORD_CORRECT, _TSM_WORD_HARAKAT, _TSM_WORD_WRONG):
                    cnt += 1
        return cnt

    def _current_ayah_index(self) -> int:
        idx = int(self._lib.tsm_session_current_ayah_index(self._committed))
        n = self._committed.contents.n
        if idx < 0:
            return max(0, n - 1)
        return min(idx, max(0, n - 1))

    def _ayah_end_tanzil_slot(self, a_idx: int) -> int:
        if 0 <= a_idx < len(self._ayah_tanzil_offsets):
            start, cnt = self._ayah_tanzil_offsets[a_idx]
            return max(0, start + cnt - self.start_word_offset)
        return len(self.ref_words)

    def _golden_to_tanzil_slot(self, a_idx: int, g_idx: int) -> int:
        if not (0 <= a_idx < len(self._ayah_tanzil_offsets)):
            return len(self.ref_words)
        start, t_cnt = self._ayah_tanzil_offsets[a_idx]
        g_cnt = self._committed.contents.ayahs[a_idx].n_words if a_idx < self._committed.contents.n else t_cnt
        if g_cnt <= 0 or t_cnt <= 0:
            return max(0, start - self.start_word_offset)
        rel = g_idx if g_cnt == t_cnt else min(t_cnt - 1, int(g_idx * t_cnt / g_cnt))
        return max(0, start + rel - self.start_word_offset)

    # ---- Audio feeding with internal 1.0 s leading silence (Mitigation 1) ---------------------

    def _ensure_engine(self) -> None:
        if self._engine is not None:
            return
        if self._model_handle is None and self._model_loader is not None:
            _, self._model_handle = self._model_loader()
        if self._model_handle is None:
            raise RuntimeError("Golden model handle is required to feed audio.")
        eng = self._lib.tsm_engine_new(self._model_handle)
        if not eng:
            self.error = "engine-crashed"
            raise MemoryError("tsm_engine_new failed")
        self._engine = eng
        self._lib.tsm_lane_reset(self._lane)
        self._expecting_ayah = -1
        self._update_engine_expect()
        # Mitigation 1: ALWAYS prepend 1.0 s of internal silence before first real audio
        if not self._lead_fed:
            self._lead_fed = True
            zeros = (c_float * CHUNK_SAMPLES)()
            n_lead_chunks = max(1, LEAD_SILENCE_SAMPLES // CHUNK_SAMPLES)
            for _ in range(n_lead_chunks):
                self._lib.tsm_engine_feed(self._engine, zeros, CHUNK_SAMPLES)
                self._drain_events()

    def _update_engine_expect(self) -> None:
        """Inform Golden's decoder of ayah-1..+2 in normal/light mode; strict mode stays blind."""
        if self._engine is None or self._committed is None:
            return
        if self.mode == "strict":
            if self._expecting_ayah != 0:
                self._expecting_ayah = 0
                self._lib.tsm_engine_expect(self._engine, None, 0)
            return
        cur_idx = self._current_ayah_index()
        if not (0 <= cur_idx < len(self.ayat)):
            return
        ayah_num = self.ayat[cur_idx].ayah
        if ayah_num == self._expecting_ayah:
            return
        self._expecting_ayah = ayah_num
        rows = (_Span * 4)()
        n = 0
        tbl = self._native.table()
        for a in range(ayah_num - 1, ayah_num + 3):
            if a >= 1 and self._lib.tsm_table_get(tbl, self.surah, a, ctypes.byref(rows[n])):
                n += 1
        self._lib.tsm_engine_expect(self._engine, rows, n)

    def _poll_engine_events(self) -> list[tuple[str, str, float, bool, str]]:
        out: list[tuple[str, str, float, bool, str]] = []
        ev = _Event()
        while self._lib.tsm_engine_poll(self._engine, ctypes.byref(ev)):
            kind = _EVENT_KINDS[ev.kind] if 0 <= ev.kind < len(_EVENT_KINDS) else "error"
            text = _from_cps(ev.text, ev.n) if kind in ("partial", "final") else ""
            reason = ev.reason.decode("utf-8", "replace") if kind == "error" and ev.reason else ""
            out.append((kind, text, float(ev.level), bool(ev.speech), reason))
        return out

    def feed_audio(self, samples: np.ndarray) -> None:
        """Feed 16 kHz mono float32 audio samples (automatically prepends 1 s lead silence)."""
        if self.done or self.error == "engine-crashed":
            return
        if samples is None or len(samples) == 0:
            return
        self._ensure_engine()
        arr = np.ascontiguousarray(samples.reshape(-1), dtype=np.float32)
        self._total_audio_s += len(arr) / float(RATE)
        self._leftover.frombytes(arr.tobytes())

        at = 0
        total = len(self._leftover)
        while total - at >= CHUNK_SAMPLES and not self.done:
            chunk = self._leftover[at : at + CHUNK_SAMPLES]
            base = chunk.buffer_info()[0]
            self._lib.tsm_engine_feed(self._engine, ctypes.cast(base, POINTER(c_float)), CHUNK_SAMPLES)
            at += CHUNK_SAMPLES
            self._drain_events()
        self._leftover = self._leftover[at:]

    def end_audio(self) -> None:
        """Finish any open take, drain all finals, and finalize stalled/unreached words."""
        if self._engine is not None and not self.done:
            if len(self._leftover) > 0:
                base = self._leftover.buffer_info()[0]
                self._lib.tsm_engine_feed(self._engine, ctypes.cast(base, POINTER(c_float)), len(self._leftover))
                self._leftover = array.array("f")
                self._drain_events()
            self._ending = True
            self._lib.tsm_engine_end(self._engine)
            self._drain_events()
        self._finalize_incomplete_words()

    def hear_phonemes(self, phonemes: str, *, final: bool = True) -> None:
        """Grade a Golden phoneme script directly (used for fast deterministic tests)."""
        if final:
            self._process_final(phonemes)
        else:
            self._judge_hypothesis(phonemes, final=False, tail=False)

    def _drain_events(self) -> None:
        events = self._poll_engine_events()
        reset = False
        for kind, text, level, speech, reason in events:
            if kind == "level":
                self.level = level
                self.speech = speech
                if speech:
                    self._speech_seen = True
            elif kind == "error":
                self.error = reason
            elif kind == "partial":
                if text.strip():
                    self._speech_seen = True
                self._pending_partial = text
                reset |= self._judge_hypothesis(text, final=False, tail=False)
                self._settle = SETTLE_CHUNKS if text.strip() else -1
            elif kind == "final":
                self._settle = -1
                self._pending_partial = ""
                reset |= self._process_final(text)
        if self._settle == 0 and self._pending_partial:
            reset |= self._judge_hypothesis(self._pending_partial, final=False, tail=True)
        if self._settle >= 0:
            self._settle -= 1

        if self._finish_session is not None:
            complete = self._finish_session
            self._finish_session = None
            shown_backup = self._shown_words
            self._ending = True
            self._lib.tsm_engine_end(self._engine)
            self._drain_events()
            if self.done:
                self._lib.tsm_session_free(complete)
            else:
                self._lib.tsm_session_free(self._committed)
                self._committed = complete
                self._shown_words = shown_backup
                self.done = True
        elif reset and not self.done and self._engine is not None:
            self._lib.tsm_engine_reset_ayah(self._engine)

    # ---- Core judging + Mitigations 2, 3, 5 ---------------------------------------------------

    def _strip_preamble_phonemes(self, raw_text: str) -> str:
        """Strip or ignore isti'adha (anywhere) and optional basmala (before non-Fatiha start).

        Returns empty string if the entire utterance is preamble that should be ignored
        without grading, marking, or counting.
        """
        cleaned = _clean_phonemes(raw_text)
        if not cleaned:
            return ""
        skel = self._native.skeleton(cleaned)
        if not skel:
            return cleaned

        # 1. Isti'adha: ignore before passage starts AND if repeated mid-session after pause
        #    (including split chunks like 'لله من الشيطان الرج' + 'يم').
        if (
            _skeleton_similarity(skel, _ISTIADHA_SKEL) >= 0.55
            or (len(skel) >= 3 and skel in _ISTIADHA_SKEL)
            or (
                any(tok in skel for tok in ("شطنرجم", "شطنرج", "منشطن", "ءعذبله", "لهمنشطن"))
                and len(skel) <= len(_ISTIADHA_SKEL) + 4
            )
        ):
            return ""

        # Isti'adha followed immediately by target words in the same utterance: strip prefix.
        if len(skel) > len(_ISTIADHA_SKEL) + 2 and (
            _skeleton_similarity(skel[: len(_ISTIADHA_SKEL)], _ISTIADHA_SKEL) >= 0.65
            or "شطنرجم" in skel[:22]
        ):
            # Walk cleaned phonemes to find end of 'رجم' tail of الرجيم
            tail_pos = skel.find("رجم", 0, 22)
            if tail_pos >= 0:
                target_skel_len = tail_pos + 3
                cut = 0
                for idx in range(1, len(cleaned) + 1):
                    if len(self._native.skeleton(cleaned[:idx])) >= target_skel_len:
                        cut = idx
                        break
                if cut > 0:
                    cleaned = cleaned[cut:].lstrip()
                    if not cleaned:
                        return ""
                    skel = self._native.skeleton(cleaned)

        # 2. Optional basmala before target passage starts (non-Fatiha 1:1).
        is_fatiha_start = self.surah == 1 and self.start_ayah == 1 and self.start_word_offset == 0
        if not is_fatiha_start and self._count_judged(self._committed) == 0:
            if _skeleton_similarity(skel, _BASMALA_SKEL) >= 0.68 or (
                len(skel) >= 5 and skel in _BASMALA_SKEL
            ):
                return ""
            if len(skel) > len(_BASMALA_SKEL) + 2 and (
                _skeleton_similarity(skel[: len(_BASMALA_SKEL)], _BASMALA_SKEL) >= 0.68
            ):
                target_skel_len = len(_BASMALA_SKEL)
                cut = 0
                for idx in range(1, len(cleaned) + 1):
                    if len(self._native.skeleton(cleaned[:idx])) >= target_skel_len:
                        cut = idx
                        break
                if cut > 0:
                    cleaned = cleaned[cut:].lstrip()
                    if not cleaned:
                        return ""

        return cleaned

    def _judge_hypothesis(self, text: str, *, final: bool, tail: bool) -> bool:
        if self.done:
            return False
        stripped = self._strip_preamble_phonemes(text)
        if not stripped:
            return False
        s_copy = self._lib.tsm_session_copy(self._committed)
        cps, n = _to_cps(stripped)
        outcome = self._lib.tsm_lane_judge(self._lane, s_copy, self.surah, cps, n, final, tail)
        if outcome != _TSM_OUTCOME_GRADED:
            self._lib.tsm_session_free(s_copy)
            return False

        snap = self._snapshot_session(s_copy)
        old_judged = sum(
            1
            for ay in self._shown_words
            for w in ay
            if w.status in ("correct", "harakat", "wrong")
        )
        new_judged = sum(
            1
            for ay in snap
            for w in ay
            if w.status in ("correct", "harakat", "wrong")
        )
        if new_judged > old_judged:
            # Partial recognition that advances words is real progress: do not let the
            # stall watchdog turn an uninterrupted long ayah into a false missing word.
            self._last_progress_audio_s = self._total_audio_s
            self._last_progress_wall = time.monotonic()
        self._shown_words = snap
        # Track words that entered `wrong` and later healed via self-correction
        for a_idx, ay_words in enumerate(snap):
            for w_idx, w in enumerate(ay_words):
                key = (a_idx, w_idx)
                if w.status == "wrong":
                    self._ever_errored.add(key)
                elif w.status in ("correct", "harakat") and key in self._ever_errored:
                    self._self_corrected.add(key)

        current = int(self._lib.tsm_session_current_ayah_index(s_copy))
        complete = bool(self._lib.tsm_session_all_complete(s_copy))
        if complete and not final and self._engine is not None and not self._ending:
            if self._finish_session is not None:
                self._lib.tsm_session_free(self._finish_session)
            self._finish_session = s_copy
        elif final or complete:
            self._lib.tsm_session_free(self._committed)
            self._committed = s_copy
            self.done = complete
            self._update_engine_expect()
        else:
            self._lib.tsm_session_free(s_copy)

        if (
            current > self._last_reset
            and 0 <= current < len(self._shown_words)
            and self._shown_words[current]
            and self._shown_words[current][0].status in ("pending", "current")
        ):
            self._last_reset = current
            return True
        return False

    def _is_istiadha_or_optional_basmala(self, skel: str) -> bool:
        if not skel:
            return False
        if _skeleton_similarity(skel, _ISTIADHA_SKEL) >= 0.70:
            return True
        if (
            self.start_ayah == 1
            and self.surah not in (1, 9)
            and _skeleton_similarity(skel, _BASMALA_SKEL) >= 0.70
        ):
            return True
        return False

    def _add_extra(self, before_slot_index: int, text: str, ayah: int, key: str) -> None:
        clean_t = text.strip()
        if not clean_t or key in self._extra_keys:
            return
        self._extra_keys.add(key)
        self.extras.append(
            GoldenExtraRecord(
                before_slot_index=max(0, min(len(self.ref_words), before_slot_index)),
                text=clean_t,
                ayah=ayah,
                key=key,
            )
        )

    def _analyze_ayah_phonemes(self, a_idx: int, final_clean: str) -> None:
        """Inspect matcher_grade for near-twin swaps (Mitigation 5) and mid-ayah extra gaps (Mitigation 2)."""
        if not (0 <= a_idx < len(self._spans)):
            return
        ayah_num, exp_p, cuts = self._spans[a_idx]
        if not exp_p or not cuts or not final_clean:
            return
        mg = self._native.matcher_grade(exp_p, cuts, final_clean, complete=True)
        is_ta_last = self._ayah_last_is_ta[a_idx] if a_idx < len(self._ayah_last_is_ta) else False
        n_words = len(cuts)

        # Mitigation 5: Near-twin letter comparison on CORRECT words (used in strict mode)
        for mw in mg.words:
            if mw.grade == _TSM_GRADE_CORRECT and mw.exp_phonemes and mw.heard_phonemes:
                swaps = find_golden_near_twin_swaps(
                    self._native,
                    mw.exp_phonemes,
                    mw.heard_phonemes,
                    is_ta_marbuta_end=(is_ta_last and mw.word_index == n_words - 1),
                )
                if swaps:
                    self._near_twin_map[(a_idx, mw.word_index)] = swaps

        # Mitigation 2 (mid-ayah inserted extra word): Golden's tsm_heard_slice absorbs any
        # inserted consonants between consecutive words into an adjacent word's heard_phonemes.
        # Detect a substantial surplus (>= 4 consonants) on a word whose heard_skel cleanly
        # starts or ends with exp_skel (meaning the expected word WAS said, plus an extra word)
        # while forgiving immediate single-word repetition and self-correction.
        prev_exp_by_idx = {mw.word_index: self._native.skeleton(mw.exp_phonemes) for mw in mg.words}
        for mw in mg.words:
            if mw.grade not in (_TSM_GRADE_CORRECT, _TSM_GRADE_HARAKAT, _TSM_GRADE_MADD, _TSM_GRADE_WRONG):
                continue
            if not mw.exp_phonemes or not mw.heard_phonemes:
                continue
            exp_skel = prev_exp_by_idx.get(mw.word_index, "")
            heard_skel = self._native.skeleton(mw.heard_phonemes)
            if len(exp_skel) < 2:
                continue
            surplus_len = len(heard_skel) - len(exp_skel)
            if surplus_len < 4 or len(heard_skel) < max(len(exp_skel) + 4, int(len(exp_skel) * 1.65)):
                continue
            # Require the expected word skeleton to appear cleanly as prefix or suffix of heard_skel
            if heard_skel.endswith(exp_skel):
                surplus_skel = heard_skel[: -len(exp_skel)]
                is_prefix_surplus = True
            elif heard_skel.startswith(exp_skel):
                surplus_skel = heard_skel[len(exp_skel) :]
                is_prefix_surplus = False
            else:
                continue
            if len(surplus_skel) < 4:
                continue
            # Forgive immediate repetition of this word or its immediate neighbor
            if _skeleton_similarity(surplus_skel, exp_skel) >= 0.55:
                continue
            prev_skel = prev_exp_by_idx.get(mw.word_index - 1, "")
            if prev_skel and _skeleton_similarity(surplus_skel, prev_skel) >= 0.55:
                continue
            next_skel = prev_exp_by_idx.get(mw.word_index + 1, "")
            if next_skel and _skeleton_similarity(surplus_skel, next_skel) >= 0.55:
                continue
            # Forgive self-correction or leading Isti'adha/optional Basmala
            if (a_idx, mw.word_index) in self._ever_errored and mw.grade != _TSM_GRADE_WRONG:
                continue
            if self._is_istiadha_or_optional_basmala(surplus_skel):
                continue
            # Extract readable slice for the surplus portion
            cut_pos = max(1, len(mw.heard_phonemes) - len(mw.exp_phonemes))
            surplus_phonemes = (
                mw.heard_phonemes[:cut_pos]
                if is_prefix_surplus
                else mw.heard_phonemes[len(mw.exp_phonemes) :]
            )
            readable_extra = self._native.readable(surplus_phonemes) or surplus_skel
            slot_pos = self._golden_to_tanzil_slot(
                a_idx, mw.word_index if is_prefix_surplus else mw.word_index + 1
            )
            self._add_extra(
                slot_pos,
                readable_extra,
                ayah_num,
                f"surplus:{a_idx}:{mw.word_index}:{surplus_skel}",
            )

    def _check_extra_repeated_ayah(self, final_clean: str, cur_a_idx: int) -> bool:
        """Mitigation 2: detect an entire repeated completed ayah (≥ 2 words) that made no forward progress."""
        skel = self._native.skeleton(final_clean)
        if len(skel) < 4 or self._is_istiadha_or_optional_basmala(skel):
            return False
        best_match: Optional[tuple[float, int, int]] = None  # (score, prev_idx, ayah_num)
        for prev_idx in range(min(cur_a_idx, len(self._spans))):
            c_ay = self._committed.contents.ayahs[prev_idx]
            if not c_ay.complete or c_ay.n_words < 2:
                continue
            ayah_num, exp_p, cuts = self._spans[prev_idx]
            mg = self._native.matcher_grade(exp_p, cuts, final_clean, complete=True)
            ratio = mg.matched / float(max(1, mg.span_length))
            exp_skel_len = len(self._native.skeleton(exp_p))
            len_ratio = min(len(skel), exp_skel_len) / float(max(1, max(len(skel), exp_skel_len)))
            combined = 0.65 * ratio + 0.35 * len_ratio
            # Must match the completed ayah strongly and have compatible length
            if ratio >= 0.68 and mg.matched >= 4 and len_ratio >= 0.60:
                if best_match is None or (combined, prev_idx) > (best_match[0], best_match[1]):
                    best_match = (combined, prev_idx, ayah_num)
        if best_match is None:
            return False
        _, prev_idx, ayah_num = best_match
        tanzil_words = tokenize_reference_ayat([self.ayat[prev_idx]])
        pos = self._ayah_end_tanzil_slot(prev_idx)
        for wi, tw in enumerate(tanzil_words):
            self._add_extra(
                pos,
                tw.text,
                ayah_num,
                f"rep-ayah:{prev_idx}:{len(self.all_finals)}:{wi}",
            )
        return True

    def _try_lookahead_resync(self, final_clean: str, cur_a_idx: int, before_judged: int, after_judged: int) -> bool:
        """Mitigation 3: when a finalized take stalls cur_a_idx, resync forward to a matching later ayah."""
        if cur_a_idx + 1 >= len(self._spans):
            return False
        skel = self._native.skeleton(final_clean)
        if len(skel) < 4:
            return False

        # Compare full-ayah match coverage against current ayah vs lookahead ayat
        _, cur_exp, cur_cuts = self._spans[cur_a_idx]
        cur_mg = self._native.matcher_grade(cur_exp, cur_cuts, final_clean, complete=True)
        cur_full_len = max(1, len(self._native.skeleton(cur_exp)), cur_mg.span_length)
        cur_ratio = cur_mg.matched / float(cur_full_len)

        candidates: list[tuple[int, float, MatcherGradeDetail]] = []
        for t_idx in range(cur_a_idx + 1, min(len(self._spans), cur_a_idx + 4)):
            _, t_exp, t_cuts = self._spans[t_idx]
            t_mg = self._native.matcher_grade(t_exp, t_cuts, final_clean, complete=True)
            t_full_len = max(1, len(self._native.skeleton(t_exp)), t_mg.span_length)
            t_ratio = t_mg.matched / float(t_full_len)
            if t_ratio >= 0.72 and t_mg.matched >= 4:
                if t_ratio >= cur_ratio + 0.15 or (after_judged == before_judged and cur_ratio < 0.65):
                    candidates.append((t_idx, t_ratio, t_mg))

        if not candidates:
            return False
        candidates.sort(key=lambda x: x[1], reverse=True)
        # Require a unique best re-anchor hit so similar verses stay neutral instead of mis-anchoring.
        if len(candidates) >= 2 and (candidates[0][1] - candidates[1][1]) < 0.08:
            return False
        best_target = candidates[0]

        target_idx, _, target_mg = best_target
        _, target_exp, _ = self._spans[target_idx]

        # Distinguish skipped ayah (e.g. mistake_0: 1:4 arrives on 1:3) vs substituted ayah
        # followed by target ayah in the same final (e.g. mistake_7: 114:3 + 114:3 arrives on 114:2).
        target_skel = self._native.skeleton(target_exp)
        has_substituted_prefix = (
            target_mg.prefix_length >= 4
            or (len(target_skel) >= 4 and len(skel) >= int(len(target_skel) * 1.65))
        )

        # Mark stalled/skipped words in cur_a_idx .. target_idx - 1
        for skip_a in range(cur_a_idx, target_idx):
            c_ay = self._committed.contents.ayahs[skip_a]
            if skip_a == cur_a_idx and has_substituted_prefix:
                # Extract the leading prefix spoken in place of cur_a_idx
                prefix_end = (
                    target_mg.prefix_length
                    if target_mg.prefix_length >= 4
                    else max(4, len(final_clean) - len(target_exp))
                )
                prefix_readable = self._native.readable(final_clean[:prefix_end])
                for w_idx in range(c_ay.n_words):
                    st = c_ay.words[w_idx].status
                    if st in (_TSM_WORD_PENDING, _TSM_WORD_CURRENT, _TSM_WORD_WRONG):
                        # Mark first unjudged word substituted with heard text; remaining wrong/missing
                        heard_txt = prefix_readable if w_idx == 0 else ""
                        h_cps, h_n = _to_cps(heard_txt)
                        self._lib.tsm_session_mark(
                            self._committed, _WordRef(skip_a, w_idx), h_cps, h_n, _TSM_WORD_WRONG
                        )
                        self._forced_status[(skip_a, w_idx)] = (
                            "substituted" if heard_txt else "missing",
                            heard_txt,
                        )
            else:
                for w_idx in range(c_ay.n_words):
                    st = c_ay.words[w_idx].status
                    if st in (_TSM_WORD_PENDING, _TSM_WORD_CURRENT, _TSM_WORD_WRONG):
                        empty_cps, _ = _to_cps("")
                        self._lib.tsm_session_mark(
                            self._committed, _WordRef(skip_a, w_idx), empty_cps, 0, _TSM_WORD_WRONG
                        )
                        self._forced_status[(skip_a, w_idx)] = ("missing", "")

        # Advance Golden's session cursor cleanly to target_idx and reset lane
        self._lib.tsm_session_complete_crossed_ayahs(self._committed, cur_a_idx, target_idx)
        self._lib.tsm_session_seed_cursor(self._committed, target_idx)
        self._lib.tsm_lane_reset(self._lane)
        self._update_engine_expect()
        self._stalled_resync_count += 1

        # Grade the matching portion on target_idx
        tail_phonemes = (
            final_clean[target_mg.prefix_length :]
            if target_mg.prefix_length >= 4 and len(final_clean) - target_mg.prefix_length >= 4
            else final_clean
        )
        self._judge_hypothesis(tail_phonemes, final=True, tail=True)
        self._analyze_ayah_phonemes(target_idx, tail_phonemes)
        self._shown_words = self._snapshot_session(self._committed)
        return True

    def _process_final(self, raw_text: str) -> bool:
        cleaned = self._strip_preamble_phonemes(raw_text)
        if not cleaned:
            return False

        self.all_finals.append(cleaned)
        readable_txt = self._native.readable(cleaned)
        if readable_txt:
            self.all_readable_finals.append(readable_txt)

        # Case 1: Extra speech after session already completed
        if self.done:
            skel = self._native.skeleton(cleaned)
            if len(skel) >= 3 and not self._is_istiadha_or_optional_basmala(skel):
                # Forgive immediate 1-word repeat of the very last expected word
                last_ayah_num, last_exp, last_cuts = self._spans[-1]
                last_start = last_cuts[-2] if len(last_cuts) >= 2 else 0
                last_word_skel = self._native.skeleton(last_exp[last_start : last_cuts[-1]])
                if _skeleton_similarity(skel, last_word_skel) < 0.65:
                    self._add_extra(
                        len(self.ref_words),
                        readable_txt,
                        last_ayah_num,
                        f"post-done:{len(self.all_finals)}:{skel[:12]}",
                    )
            return False

        cur_before = self._current_ayah_index()
        before_judged = self._count_judged(self._committed)
        was_complete_before = [
            bool(self._committed.contents.ayahs[i].complete)
            for i in range(self._committed.contents.n)
        ]

        reset = self._judge_hypothesis(raw_text, final=True, tail=True)
        after_judged = self._count_judged(self._committed)
        cur_after = self._current_ayah_index()

        if after_judged > before_judged:
            self._last_progress_audio_s = self._total_audio_s
            self._last_progress_wall = time.monotonic()

        # Analyze any ayat touched or completed by this final (for near-twin & mid-ayah extras)
        for a_idx in range(cur_before, min(len(self._spans), cur_after + 1)):
            if a_idx < self._committed.contents.n:
                if self._committed.contents.ayahs[a_idx].complete or (after_judged > before_judged and a_idx == cur_before):
                    self._analyze_ayah_phonemes(a_idx, cleaned)

        # If this final made ZERO progress: check repeated completed ayah first, then lookahead resync!
        if after_judged == before_judged:
            if self._check_extra_repeated_ayah(cleaned, cur_before):
                return reset
            if self._try_lookahead_resync(cleaned, cur_before, before_judged, after_judged):
                self._last_progress_audio_s = self._total_audio_s
                self._last_progress_wall = time.monotonic()
                return True
            self._unconsumed_finals_by_ayah.setdefault(cur_before, []).append(readable_txt)
        else:
            # Even if 1 word changed (e.g. mistake_0 marked 1:3 word 0 'wrong' with 'مَالِ'),
            # if cur_before is STILL incomplete and a later ayah matches much better, resync!
            if (
                cur_before < self._committed.contents.n
                and not self._committed.contents.ayahs[cur_before].complete
                and not was_complete_before[cur_before]
            ):
                if self._try_lookahead_resync(cleaned, cur_before, before_judged, after_judged):
                    self._last_progress_audio_s = self._total_audio_s
                    self._last_progress_wall = time.monotonic()
                    return True

        return reset

    def check_stall_watchdog(self, now: Optional[float] = None) -> Optional[tuple[int, int, str]]:
        """Mitigation 3 (live watchdog): finalize & resync a stalled word if stuck past timeout.

        Returns `(ayah_idx, word_idx, reason)` when triggered (producing ONE alert), else None.
        """
        if self.done or not self._speech_seen:
            return None
        ts = time.monotonic() if now is None else now
        if self.speech:
            # Active speech is not a stalled session. Keep the watchdog clock fresh so
            # continuous long ayat are never cut into false missing words; the timeout
            # only starts once speech has actually stopped.
            self._last_progress_audio_s = self._total_audio_s
            self._last_progress_wall = ts
            return None
        stalled_audio = self._total_audio_s - self._last_progress_audio_s
        stalled_wall = ts - self._last_progress_wall
        if stalled_audio < self.stall_timeout_s and stalled_wall < self.stall_timeout_s:
            return None

        # First attempt lookahead resync with any pending partial phonemes
        cur_a = self._current_ayah_index()
        if self._pending_partial.strip():
            cleaned = _clean_phonemes(self._pending_partial)
            if self._try_lookahead_resync(cleaned, cur_a, 0, 0):
                self._pending_partial = ""
                self._last_progress_audio_s = self._total_audio_s
                self._last_progress_wall = ts
                return (cur_a, 0, "stall-resync")

        # Never mark unheard pending/current words as missing or advance the cursor
        # during live recitation: pending words stay pending until the reciter speaks
        # or finishes the session. Only finalize if there is an actual unconsumed
        # wrong utterance already heard for this ayah.
        unconsumed = self._unconsumed_finals_by_ayah.get(cur_a)
        if not unconsumed:
            return None

        c_ay = self._committed.contents.ayahs[cur_a]
        stalled_w = -1
        for w_idx in range(c_ay.n_words):
            if c_ay.words[w_idx].status in (_TSM_WORD_PENDING, _TSM_WORD_CURRENT):
                stalled_w = w_idx
                break
        if stalled_w < 0:
            return None

        heard_txt = unconsumed.pop(0)
        h_cps, h_n = _to_cps(heard_txt)
        ref = _WordRef(cur_a, stalled_w)
        self._lib.tsm_session_mark(self._committed, ref, h_cps, h_n, _TSM_WORD_WRONG)
        self._lib.tsm_session_advance_cursor_after(self._committed, ref)
        self._forced_status[(cur_a, stalled_w)] = ("substituted", heard_txt)
        self._shown_words = self._snapshot_session(self._committed)
        self.done = bool(self._lib.tsm_session_all_complete(self._committed))
        self._last_progress_audio_s = self._total_audio_s
        self._last_progress_wall = ts
        self._stalled_resync_count += 1
        return (cur_a, stalled_w, "substituted")

    def skip_at(self, a_idx: int, w_idx: int) -> None:
        """Advance Golden's session cursor when the user clicks «تخطي»."""
        if self.done or not (0 <= a_idx < self._committed.contents.n):
            return
        c_ay = self._committed.contents.ayahs[a_idx]
        if not (0 <= w_idx < c_ay.n_words):
            return
        self._skipped_by_user.add((a_idx, w_idx))
        ref = _WordRef(a_idx, w_idx)
        cur_st = c_ay.words[w_idx].status
        if cur_st in (_TSM_WORD_PENDING, _TSM_WORD_CURRENT):
            empty_cps, _ = _to_cps("")
            self._lib.tsm_session_mark(self._committed, ref, empty_cps, 0, _TSM_WORD_WRONG)
            self._forced_status[(a_idx, w_idx)] = ("missing", "")
        self._lib.tsm_session_advance_cursor_after(self._committed, ref)
        self._shown_words = self._snapshot_session(self._committed)
        self.done = bool(self._lib.tsm_session_all_complete(self._committed))
        self._last_progress_audio_s = self._total_audio_s
        self._last_progress_wall = time.monotonic()

    def _finalize_incomplete_words(self) -> None:
        """Finalize any remaining pending/current words at end of audio so sessions never stall."""
        if self._committed is None:
            return
        sess = self._committed.contents
        for a_idx in range(sess.n):
            c_ay = sess.ayahs[a_idx]
            unconsumed = list(self._unconsumed_finals_by_ayah.get(a_idx, ()))
            used_unconsumed = False
            for w_idx in range(c_ay.n_words):
                cw = c_ay.words[w_idx]
                if cw.excluded or (a_idx, w_idx) in self._hinted:
                    continue
                if cw.status in (_TSM_WORD_PENDING, _TSM_WORD_CURRENT):
                    heard_existing = _from_cps(cw.spoken, cw.spoken_len)
                    if heard_existing:
                        self._forced_status[(a_idx, w_idx)] = ("substituted", heard_existing)
                    elif unconsumed and not used_unconsumed:
                        used_unconsumed = True
                        self._forced_status[(a_idx, w_idx)] = ("substituted", unconsumed[0])
                    else:
                        self._forced_status[(a_idx, w_idx)] = ("missing", "")
        self._shown_words = self._snapshot_session(self._committed)

    # ---- Map Golden word states -> Tanzil ReferenceWord slots & ComparisonReport --------------

    def map_to_tanzil_slots(self) -> list[dict[str, Any]]:
        """Project current Golden ayah/word states onto Tasmee3's Tanzil ReferenceWord list."""
        mapped: list[dict[str, Any]] = []
        sess_words = self._shown_words

        global_t = 0
        for a_idx, ay in enumerate(self.ayat):
            t_refs = tokenize_reference_ayat([ay])
            g_words = sess_words[a_idx] if a_idx < len(sess_words) else []
            t_cnt = len(t_refs)
            g_cnt = len(g_words)

            for t_i, rw in enumerate(t_refs):
                if global_t < self.start_word_offset:
                    global_t += 1
                    continue
                slot_idx = global_t - self.start_word_offset
                global_t += 1

                if g_cnt == 0:
                    gw = None
                    g_idx = t_i
                else:
                    g_idx = t_i if g_cnt == t_cnt else min(g_cnt - 1, int(t_i * g_cnt / max(1, t_cnt)))
                    gw = g_words[g_idx]

                forced = self._forced_status.get((a_idx, g_idx))
                swaps = self._near_twin_map.get((a_idx, g_idx), [])
                self_corr = (a_idx, g_idx) in self._self_corrected

                mapped.append(
                    {
                        "slot_index": slot_idx,
                        "ayah_idx": a_idx,
                        "golden_idx": g_idx,
                        "ref": rw,
                        "golden_status": gw.status if gw else "pending",
                        "reason": gw.reason if gw else None,
                        "heard": (forced[1] if forced else (gw.heard if gw else "")),
                        "forced_kind": forced[0] if forced else None,
                        "near_twin_swaps": swaps,
                        "self_corrected": self_corr,
                    }
                )
        return mapped

    def calm_isolated_substitutions(self, mapped: list[dict[str, Any]]) -> set[int]:
        """Slots to show amber instead of red under calm sensitivity.

        Calm mode ("when unsure, mark amber without beep, never red") never
        commits a lone misheard word surrounded by otherwise correct recitation
        as a red mistake. A real mistake cluster (missing word, substitution next
        to another red mismatch, multi-word slip) still commits red. This keeps
        deliberate mistakes detectable while single-word ASR slips in a fluent
        passage stay amber until reviewed.
        """
        if self.alert_sensitivity != "calm":
            return set()
        red_indices: set[int] = set()
        for entry in mapped:
            if entry["forced_kind"] in ("missing", "substituted") or entry["golden_status"] == "wrong":
                red_indices.add(int(entry["slot_index"]))
        isolated: set[int] = set()
        for entry in mapped:
            if entry["golden_status"] != "wrong" or entry["forced_kind"] is not None:
                continue
            heard_txt = entry.get("heard") or ""
            if not heard_txt:
                continue
            idx = int(entry["slot_index"])
            if (idx - 1) not in red_indices and (idx + 1) not in red_indices:
                isolated.add(idx)
                continue
            # Even in a cluster, if the heard skeleton closely matches the expected
            # word (acoustic/alignment ambiguity), keep it amber rather than red.
            ref_obj = entry.get("ref")
            if ref_obj is not None:
                exp_skel = self._native.skeleton(ref_obj.text)
                heard_skel = self._native.skeleton(heard_txt)
                if exp_skel and heard_skel and _skeleton_similarity(exp_skel, heard_skel) >= 0.65:
                    isolated.add(idx)
        return isolated

    def build_report(
        self,
        *,
        similar_index: Optional[SimilarVerseIndex] = None,
        similar_index_getter: Optional[Any] = None,
        hinted_slots: Optional[set[int]] = None,
    ) -> ComparisonReport:
        """Build Tasmee3's canonical ComparisonReport from the finalized Golden session."""
        self._finalize_incomplete_words()
        hinted_set = hinted_slots or set()
        mapped = self.map_to_tanzil_slots()

        extras_by_pos: dict[int, list[GoldenExtraRecord]] = {}
        for ex in self.extras:
            extras_by_pos.setdefault(ex.before_slot_index, []).append(ex)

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
        uncertain_mismatch = 0
        calm_isolated = self.calm_isolated_substitutions(mapped)

        def _emit_extras(pos: int) -> None:
            for ex in extras_by_pos.get(pos, ()):
                counts["extra"] += 1
                word_diffs.append(
                    WordDiff(
                        status="extra",
                        layer1_status="extra",
                        color="red",
                        expected=None,
                        actual=ex.text,
                        surah=self.surah,
                        ayah=ex.ayah,
                        confidence=None,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="كلمة زائدة",
                        word_index_in_ayah=None,
                    )
                )

        for entry in mapped:
            idx = entry["slot_index"]
            _emit_extras(idx)
            rw: ReferenceWord = entry["ref"]
            g_status: str = entry["golden_status"]
            reason: Optional[str] = entry["reason"]
            heard: str = entry["heard"]
            forced_kind: Optional[str] = entry["forced_kind"]
            swaps: list[tuple[int, str, str]] = entry["near_twin_swaps"]
            self_corr: bool = entry["self_corrected"]

            if idx in hinted_set:
                counts["hinted"] += 1
                word_diffs.append(
                    WordDiff(
                        status="hinted",
                        layer1_status="hinted",
                        color="gold",
                        expected=rw.text,
                        actual=heard or None,
                        surah=rw.surah,
                        ayah=rw.ayah,
                        confidence=None,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="تلميح — لم تُقرأ من الذاكرة (-0.35)",
                        word_index_in_ayah=rw.word_index_in_ayah,
                    )
                )
                continue

            if forced_kind == "missing":
                counts["missing"] += 1
                word_diffs.append(
                    WordDiff(
                        status="missing",
                        layer1_status="missing",
                        color="red",
                        expected=rw.text,
                        actual=None,
                        surah=rw.surah,
                        ayah=rw.ayah,
                        confidence=None,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="كلمة ناقصة",
                        word_index_in_ayah=rw.word_index_in_ayah,
                    )
                )
            elif forced_kind == "substituted":
                counts["substituted"] += 1
                word_diffs.append(
                    WordDiff(
                        status="substituted",
                        layer1_status="substituted",
                        color="red",
                        expected=rw.text,
                        actual=heard or None,
                        surah=rw.surah,
                        ayah=rw.ayah,
                        confidence=None,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="كلمة مُبدَلة",
                        word_index_in_ayah=rw.word_index_in_ayah,
                    )
                )
            elif g_status == "correct":
                if self.mode == "strict" and swaps:
                    counts["correct"] += 1
                    counts["diacritic_possible"] += 1
                    note_ar, diffs = _near_twin_note_and_diffs(swaps)
                    word_diffs.append(
                        WordDiff(
                            status="diacritic_possible",
                            layer1_status="correct",
                            color="yellow",
                            expected=rw.text,
                            actual=heard or rw.text,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=diffs,
                            note_ar=note_ar,
                            word_index_in_ayah=rw.word_index_in_ayah,
                            harakat_reason="near_twin",
                        )
                    )
                else:
                    counts["correct"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="correct",
                            layer1_status="correct",
                            color="green",
                            expected=rw.text,
                            actual=heard or rw.text,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar=("صححتها بنفسك" if self_corr else None),
                            word_index_in_ayah=rw.word_index_in_ayah,
                            self_corrected=self_corr,
                        )
                    )
            elif g_status == "harakat":
                if self.mode == "light":
                    counts["correct"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="correct",
                            layer1_status="correct",
                            color="green",
                            expected=rw.text,
                            actual=heard or rw.text,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar=None,
                            word_index_in_ayah=rw.word_index_in_ayah,
                        )
                    )
                else:
                    counts["correct"] += 1
                    counts["diacritic_possible"] += 1
                    note_ar, diffs = _harakat_note_and_diffs(reason, rw.text)
                    word_diffs.append(
                        WordDiff(
                            status="diacritic_possible",
                            layer1_status="correct",
                            color="yellow",
                            expected=rw.text,
                            actual=heard or rw.text,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=diffs,
                            note_ar=note_ar,
                            word_index_in_ayah=rw.word_index_in_ayah,
                            harakat_reason=reason or "vowel",
                        )
                    )
            elif g_status == "wrong":
                if idx in calm_isolated:
                    counts["uncertain"] += 1
                    uncertain_mismatch += 1
                    word_diffs.append(
                        WordDiff(
                            status="uncertain",
                            layer1_status="substituted",
                            color="yellow",
                            expected=rw.text,
                            actual=heard,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=True,
                            diacritic_diffs=(),
                            note_ar="غير متأكد — استمع مجدداً وتأكد من النطق",
                            word_index_in_ayah=rw.word_index_in_ayah,
                        )
                    )
                elif heard:
                    counts["substituted"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="substituted",
                            layer1_status="substituted",
                            color="red",
                            expected=rw.text,
                            actual=heard,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar="كلمة مُبدَلة",
                            word_index_in_ayah=rw.word_index_in_ayah,
                        )
                    )
                else:
                    counts["missing"] += 1
                    word_diffs.append(
                        WordDiff(
                            status="missing",
                            layer1_status="missing",
                            color="red",
                            expected=rw.text,
                            actual=None,
                            surah=rw.surah,
                            ayah=rw.ayah,
                            confidence=None,
                            low_confidence=False,
                            diacritic_diffs=(),
                            note_ar="كلمة ناقصة",
                            word_index_in_ayah=rw.word_index_in_ayah,
                        )
                    )
            else:
                counts["missing"] += 1
                word_diffs.append(
                    WordDiff(
                        status="missing",
                        layer1_status="missing",
                        color="red",
                        expected=rw.text,
                        actual=None,
                        surah=rw.surah,
                        ayah=rw.ayah,
                        confidence=None,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="كلمة ناقصة",
                        word_index_in_ayah=rw.word_index_in_ayah,
                    )
                )

        _emit_extras(len(self.ref_words))

        score = _compute_score(
            len(self.ref_words),
            missing=counts["missing"],
            substituted=counts["substituted"],
            extra=counts["extra"],
            uncertain_mismatch=uncertain_mismatch,
            diacritic_possible=counts["diacritic_possible"],
            mode=self.mode,
            hinted=counts["hinted"],
        )

        # Mitigation 4: Similar-verse slip detection via Golden locator + SimilarVerseIndex
        transcribed_readable = " ".join(self.all_readable_finals).strip()
        err_cnt = counts["missing"] + counts["substituted"] + counts["extra"]
        slip_payload: Optional[dict[str, Any]] = None
        if err_cnt >= 2 and score < 88.0:
            eff_index = similar_index
            if eff_index is None and similar_index_getter is not None:
                eff_index = similar_index_getter()
            if eff_index is not None:
                slip_payload = self.detect_similar_verse_slip(
                    similar_index=eff_index,
                    report_score=score,
                    word_error_count=err_cnt,
                )

        leading_basmala = (
            "required"
            if (self.surah == 1 and self.start_ayah == 1)
            else (
                "omitted"
                if (self.start_ayah == 1 and self.surah != 9 and self.ayat[0].bismillah)
                else "not_applicable"
            )
        )

        return ComparisonReport(
            surah=self.surah,
            start_ayah=self.start_ayah,
            end_ayah=self.end_ayah,
            mode=self.mode,
            confidence_threshold=DEFAULT_UNCERTAIN_THRESHOLD,
            score=score,
            total_expected_words=len(self.ref_words),
            counts=counts,
            words=tuple(word_diffs),
            expected_text=self.expected_text,
            transcribed_text=transcribed_readable,
            stripped_istiadha=False,
            leading_basmala=leading_basmala,
            similar_verse_slip=slip_payload,
        )

    def detect_similar_verse_slip(
        self,
        *,
        similar_index: SimilarVerseIndex,
        report_score: float,
        word_error_count: int,
    ) -> Optional[dict[str, Any]]:
        """Detect a similar-verse slip using Golden's whole-mushaf locator + SimilarVerseIndex."""
        if word_error_count < 2 or report_score >= 88.0:
            return None
        joined_phonemes = "".join(self.all_finals)
        if not joined_phonemes:
            return None
        loc = self._native.locate(joined_phonemes)
        if loc is None:
            return None
        cand_surah = loc["surah"]
        cand_ayah = loc["ayah"]
        # Verify the located candidate actually matches the heard phonemes well
        cand_span = self._native.span(cand_surah, cand_ayah)
        if cand_span is None:
            return None
        mg = self._native.matcher_grade(cand_span[0], cand_span[1], joined_phonemes, complete=True)
        cand_ratio = mg.matched / float(max(1, mg.span_length))
        if cand_ratio < 0.65:
            return None
        return similar_index.build_slip_for_candidate(
            expected_ayat=self.ayat,
            candidate_surah=cand_surah,
            candidate_start_ayah=cand_ayah,
            confidence=min(0.99, round(cand_ratio, 3)),
            matched_words=max(3, sum(1 for w in mg.words if w.grade in (_TSM_GRADE_CORRECT, _TSM_GRADE_HARAKAT))),
        )
