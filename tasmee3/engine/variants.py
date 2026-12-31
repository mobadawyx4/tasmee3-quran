"""Accepted Hafs 'an 'Asim pronunciation & orthographic variants and sensitivity thresholds.

These variants represent legitimate Quranic recitation realizations (waqf/wasl,
Basmala, alif khanjariyya, imala/tashil, idgham/iqlab assimilation) that must
NEVER be marked as red mistakes. Deliberate word/letter substitutions remain
strictly detected.
"""

from __future__ import annotations

import re
from typing import Optional

from tasmee3.engine.normalize import normalize_word

# Alert sensitivity presets:
#   "calm"   (هادئة — default): when unsure, mark amber without beep, never red
#   "normal" (عادية): balanced threshold
#   "strict" (صارمة): stricter red marking
SENSITIVITY_THRESHOLDS: dict[str, dict[str, float]] = {
    "calm": {
        "red_min_confidence": 0.75,
        "amber_similarity_floor": 0.65,
    },
    "normal": {
        "red_min_confidence": 0.55,
        "amber_similarity_floor": 0.78,
    },
    "strict": {
        "red_min_confidence": 0.40,
        "amber_similarity_floor": 0.90,
    },
}

# Per-pair confidence thresholds for acoustically near Arabic consonant pairs.
# No global lowering: a near-letter swap is marked RED only when ASR confidence
# meets/exceeds the pair threshold (e.g. ض pronounced ظ with high confidence -> red),
# and AMBER (uncertain, no beep) when below it.
NEAR_LETTER_PAIR_THRESHOLDS: dict[frozenset[str], float] = {
    frozenset({"ض", "ظ"}): 0.78,
    frozenset({"ض", "د"}): 0.80,
    frozenset({"ص", "س"}): 0.80,
    frozenset({"ط", "ت"}): 0.80,
    frozenset({"ذ", "ظ"}): 0.82,
    frozenset({"ذ", "ز"}): 0.82,
    frozenset({"ز", "ظ"}): 0.82,
    frozenset({"ث", "س"}): 0.82,
    frozenset({"ث", "ت"}): 0.82,
    frozenset({"ك", "ق"}): 0.80,
    frozenset({"ه", "ح"}): 0.82,
    frozenset({"ح", "خ"}): 0.82,
    frozenset({"غ", "خ"}): 0.82,
}

ALLOWED_SENSITIVITIES = ("calm", "normal", "strict")
DEFAULT_SENSITIVITY = "calm"

# Explicit Hafs orthographic / qira'at / Basmala / imala / sad-seen equivalence groups.
# All entries are skeleton-normalized (no diacritics, unified alef/ya).
_EQUIVALENT_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"بسم", "باسم"}),
    frozenset({"الرحمن", "الرحمان"}),
    frozenset({"الرحيم", "الرحيمي"}),
    frozenset({"السموات", "السماوات", "سموات", "سماوات"}),
    frozenset({"هذا", "هاذا", "هذه", "هاذه", "هؤلاء", "هاؤلاء", "هذان", "هاذان"}),
    frozenset({"ذلك", "ذالك", "ذلكم", "ذالكم", "ذلكما", "ذالكما"}),
    frozenset({"لكن", "لاكن", "لكنا", "لاكنا"}),
    frozenset({"اله", "الاه", "الهكم", "الاهكم", "الهنا", "الاهنا", "الهي", "الاهي"}),
    frozenset({"الصراط", "السراط", "صراط", "سراط"}),
    frozenset({"يبصط", "يبسط", "بصطه", "بسطه", "بصطة", "بسطة"}),
    frozenset({"المصيطرون", "المسيطرون", "بمصيطر", "بمسيطر"}),
    frozenset({"مجراها", "مجريها", "مجرىها"}),
    frozenset({"اعجمي", "اءعجمي", "ااعجمي"}),
    frozenset({"الصلوه", "الصلاه", "الصلاة", "صلوه", "صلاه", "صلاة"}),
    frozenset({"الزكوه", "الزكاه", "الزكاة", "زكوه", "زكاه", "زكاة"}),
    frozenset({"الحيوه", "الحياه", "الحياة", "حيوه", "حياه", "حياة"}),
    frozenset({"الربوا", "الربا"}),
    frozenset({"مشكوه", "مشكاه", "مشكاة"}),
    frozenset({"نجوه", "نجاه", "نجاة"}),
    frozenset({"غدوه", "غداه", "غداة"}),
    frozenset({"منوه", "مناه", "مناة"}),
    frozenset({"اولئك", "اولايك", "اولائك"}),
    frozenset({"يايها", "ياايها", "يا ايها"}),
    frozenset({"يابني", "يا بني", "يابتي", "يا ابتي"}),
    frozenset({"داود", "داوود"}),
    frozenset({"طاوس", "طاووس"}),
    frozenset({"ابراهيم", "ابراهم"}),
    frozenset({"اسماعيل", "اسمعيل"}),
    frozenset({"اسحاق", "اسحق"}),
    frozenset({"سليمان", "سليمن"}),
    frozenset({"هارون", "هرون"}),
    frozenset({"قارون", "قرون"}),
    frozenset({"مالك", "ملك"}),
    frozenset({"العالمين", "العلمين"}),
)

_EQUIV_LOOKUP: dict[str, frozenset[str]] = {}
for _grp in _EQUIVALENT_GROUPS:
    for _w in _grp:
        _EQUIV_LOOKUP[_w] = _grp

_LONG_MADD_RE = re.compile(r"([اوي])\1+")


def normalize_variant_key(word: str) -> str:
    """Unified Arabic consonant skeleton shared between reference and comparison."""
    return normalize_word(str(word or "").strip())


def _collapse_long_madd(s: str) -> str:
    """Collapse ASR-elongated madd vowels (e.g. الضآااالين -> الضالين) for comparison."""
    if len(s) < 3:
        return s
    return _LONG_MADD_RE.sub(r"\1", s)


def _strip_waqf_suffix(s: str) -> str:
    """Normalize common waqf/wasl endings: ة<->ه, trailing tanween alif, trailing vowel."""
    if len(s) >= 3 and s.endswith("ة"):
        return s[:-1] + "ه"
    return s


def near_letter_pair_threshold(expected_word: str, actual_word: str) -> Optional[float]:
    """Return the per-pair red confidence threshold if words differ by one near-letter pair."""
    exp = normalize_variant_key(expected_word)
    act = normalize_variant_key(actual_word)
    if not exp or not act or exp == act or len(exp) != len(act):
        return None
    diffs = [(e, a) for e, a in zip(exp, act) if e != a]
    if len(diffs) != 1:
        return None
    pair = frozenset(diffs[0])
    return NEAR_LETTER_PAIR_THRESHOLDS.get(pair)


def effective_red_threshold(
    expected_word: str,
    actual_word: str,
    base_threshold: float,
) -> float:
    """Return effective red confidence threshold (never lower than base_threshold)."""
    pair_thr = near_letter_pair_threshold(expected_word, actual_word)
    if pair_thr is not None:
        return max(base_threshold, pair_thr)
    return base_threshold


def is_accepted_variant(
    expected_word: str,
    actual_word: str,
    *,
    is_ayah_end: bool = False,
    is_basmala: bool = False,
) -> bool:
    """Return True if `actual_word` is a legitimate Hafs variant of `expected_word`."""
    exp = normalize_variant_key(expected_word)
    act = normalize_variant_key(actual_word)
    if not exp or not act:
        return False
    if exp == act:
        return True

    # 0. Long madd elongation tolerance (e.g. الضالين <-> الضااالين, السماء <-> السماااء)
    exp_m = _collapse_long_madd(exp)
    act_m = _collapse_long_madd(act)
    if exp_m == act_m:
        return True

    # 1. Explicit Hafs / Basmala / imala / alif-khanjariyya equivalence groups
    grp = _EQUIV_LOOKUP.get(exp) or _EQUIV_LOOKUP.get(exp_m)
    if grp is not None and (act in grp or act_m in grp):
        return True

    # 2. Taa marbuta <-> Haa (waqf/wasl realization, e.g. رحمة / رحمه)
    if _strip_waqf_suffix(exp) == _strip_waqf_suffix(act):
        return True

    # 3. Tanween fatha waqf alif (e.g. عليما <-> عليم, أحدا <-> أحد)
    if (exp.endswith("ا") and len(exp) >= 3 and exp[:-1] == act) or (
        act.endswith("ا") and len(act) >= 3 and act[:-1] == exp
    ):
        return True

    # 4. Ayah-end waqf madd / silent haa / final vowel realization
    if is_ayah_end:
        for suffix in ("ا", "ه", "ي", "و"):
            if (exp.endswith(suffix) and len(exp) >= 3 and exp[:-1] == act) or (
                act.endswith(suffix) and len(act) >= 3 and act[:-1] == exp
            ):
                return True

    # 5. Idgham / Iqlab noon->meem assimilation at word end (e.g. من -> مم before ب)
    if exp.endswith("ن") and act == exp[:-1] + "م":
        return True
    if is_basmala and exp in ("بسم", "الله", "الرحمن", "الرحيم") and act in (
        "بسم",
        "باسم",
        "الله",
        "الرحمن",
        "الرحمان",
        "الرحيم",
    ):
        return exp[0] == act[0] or (exp == "بسم" and act == "باسم")

    return False


def get_sensitivity_config(sensitivity: str | None) -> dict[str, float]:
    """Return threshold config for 'calm' | 'normal' | 'strict'."""
    key = str(sensitivity or DEFAULT_SENSITIVITY).strip().lower()
    if key not in SENSITIVITY_THRESHOLDS:
        key = DEFAULT_SENSITIVITY
    return SENSITIVITY_THRESHOLDS[key]
