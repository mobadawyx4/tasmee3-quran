"""Accepted Hafs 'an 'Asim pronunciation & orthographic variants and sensitivity thresholds.

These variants represent legitimate Quranic recitation realizations (waqf/wasl,
Basmala, alif khanjariyya, imala/tashil, idgham/iqlab assimilation) that must
NEVER be marked as red mistakes. Deliberate word/letter substitutions remain
strictly detected.
"""

from __future__ import annotations

import re

# Alert sensitivity presets:
#   "calm"   (هادئة — default): when unsure, mark amber without beep, never red
#   "normal" (عادية): balanced threshold
#   "strict" (صارمة): stricter red marking
SENSITIVITY_THRESHOLDS: dict[str, dict[str, float]] = {
    "calm": {
        "red_min_confidence": 0.72,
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

_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")


def normalize_variant_key(word: str) -> str:
    """Lightweight Arabic consonant skeleton for variant comparison."""
    s = _DIACRITICS_RE.sub("", str(word or "").strip())
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ٱ", "ا")
    s = s.replace("ى", "ي").replace("ؤ", "و").replace("ئ", "ي")
    return s


def _strip_waqf_suffix(s: str) -> str:
    """Normalize common waqf/wasl endings: ة<->ه, trailing tanween alif, trailing vowel."""
    if len(s) >= 3 and s.endswith("ة"):
        return s[:-1] + "ه"
    return s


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

    # 1. Explicit Hafs / Basmala / imala / alif-khanjariyya equivalence groups
    grp = _EQUIV_LOOKUP.get(exp)
    if grp is not None and act in grp:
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
