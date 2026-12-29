"""Arabic & Uthmani Quran text normalization, tokenization, and letter-diacritic parsing."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

# Standard Arabic tashkeel / short vowels + shadda + sukun
FATHATAN = "\u064b"
DAMMATAN = "\u064c"
KASRATAN = "\u064d"
FATHA = "\u064e"
DAMMA = "\u064f"
KASRA = "\u0650"
SHADDA = "\u0651"
SUKUN = "\u0652"
UTHMANI_SUKUN = "\u06e1"  # small high dotless head of khah (used as sukun in some mushafs)

VOWEL_MARKS = frozenset({FATHATAN, DAMMATAN, KASRATAN, FATHA, DAMMA, KASRA, SUKUN})
SHORT_VOWELS = frozenset({FATHATAN, DAMMATAN, KASRATAN, FATHA, DAMMA, KASRA})
TANWEEN_MARKS = frozenset({FATHATAN, DAMMATAN, KASRATAN})
ALL_TASHKEEL = frozenset({FATHATAN, DAMMATAN, KASRATAN, FATHA, DAMMA, KASRA, SHADDA, SUKUN, UTHMANI_SUKUN})

DAGGER_ALEF = "\u0670"
ALEF_WASLA = "\u0671"
TATWEEL = "\u0640"
MADDAH_ABOVE = "\u0653"
HAMZA_ABOVE = "\u0654"
HAMZA_BELOW = "\u0655"
ROUNDED_ZERO = "\u06df"
RECTANGULAR_ZERO = "\u06e0"
SMALL_WAW = "\u06e5"
SMALL_YEH = "\u06e6"

# Quranic waqf / stop marks and ornaments (U+06D6..U+06ED)
WAQF_MARKS = frozenset(
    {
        "\u06d6",  # ۖ
        "\u06d7",  # ۗ
        "\u06d8",  # ۘ
        "\u06d9",  # ۙ
        "\u06da",  # ۚ
        "\u06db",  # ۛ
        "\u06dc",  # ۜ
    }
)

QURAN_ORNAMENTS_AND_ANNOTATIONS = frozenset(
    {
        "\u0610", "\u0611", "\u0612", "\u0613", "\u0614", "\u0615",
        "\u0616", "\u0617", "\u0618", "\u0619", "\u061a",
        "\u06d6", "\u06d7", "\u06d8", "\u06d9", "\u06da", "\u06db",
        "\u06dc", "\u06dd", "\u06de", "\u06df", "\u06e0", "\u06e2",
        "\u06e3", "\u06e4", "\u06e5", "\u06e6", "\u06e7", "\u06e8",
        "\u06e9", "\u06ea", "\u06eb", "\u06ec", "\u06ed",
        MADDAH_ABOVE, HAMZA_ABOVE, HAMZA_BELOW, TATWEEL,
    }
)

# Punctuation / digits that might appear in ASR or pasted text
NON_ARABIC_NOISE_RE = re.compile(r"[^\u0600-\u06FF\s]")

# Explicit Uthmani <-> Imla'i normalized equivalence groups (already stripped/unified)
# Each group contains normalized skeletons that represent the exact same Quranic word.
_UTHMANI_IMLAI_GROUPS: tuple[tuple[str, ...], ...] = (
    # Defective alef words where standard Imla'i omits or includes the long alef
    ("الرحمن", "الرحمان"),
    ("رحمن", "رحمان"),
    ("الله", "اللاه"),
    ("لله", "للاه"),
    ("بالله", "باللاه"),
    ("تالله", "تاللاه"),
    ("والله", "واللاه"),
    ("فالله", "فاللاه"),
    ("اله", "الاه"),
    ("الهكم", "الاهكم"),
    ("الهنا", "الاهنا"),
    ("الهي", "الاهي"),
    ("الهك", "الاهك"),
    ("الهين", "الاهين"),
    ("الهه", "الاهه"),
    ("هذا", "هاذا"),
    ("هذه", "هاذه"),
    ("هذان", "هاذان"),
    ("هذين", "هاذين"),
    ("هؤلاء", "هاؤلاء", "هولاء", "هاولاء", "هاولا", "هولا"),
    ("ذلك", "ذالك"),
    ("ذلكم", "ذالكم"),
    ("ذلكما", "ذالكما"),
    ("ذلكن", "ذالكن"),
    ("كذلك", "كذالك"),
    ("فذلك", "فذالك"),
    ("وذلك", "وذالك"),
    ("بذلك", "بذالك"),
    ("لذلك", "لذالك"),
    ("لكن", "لاكن"),
    ("ولكن", "ولاكن"),
    ("لكنا", "لاكنا"),
    ("لكنه", "لاكنه"),
    ("لكنهم", "لاكنهم"),
    ("اولئك", "اولائك", "اوليك", "اولاءك", "اولالك"),
    ("فاولئك", "فاولائك", "فاوليك"),
    ("واولئك", "واولائك", "واوليك"),
    ("هكذا", "هاكذا"),
    ("طه", "طاها"),
    # Classic Uthmani waw-for-alef words (الصلوة/الصلاة etc.)
    ("الصلوه", "الصلاه"),
    ("صلوه", "صلاه"),
    ("صلوتهم", "صلاتهم"),
    ("صلوتك", "صلاتك"),
    ("بالصلوه", "بالصلاه"),
    ("للصلوه", "للصلاه"),
    ("والصلوه", "والصلاه"),
    ("الزكوه", "الزكاه"),
    ("زكوه", "زكاه"),
    ("والزكوه", "والزكاه"),
    ("الحيوه", "الحياه"),
    ("حيوه", "حياه"),
    ("بالحيوه", "بالحياه"),
    ("والحيوه", "والحياه"),
    ("النجوه", "النجاه"),
    ("مشكوه", "مشكاه"),
    ("الغدوه", "الغداه"),
    ("بالغدوه", "بالغداه"),
    ("الربوا", "الربا"),
    ("الربو", "الربا"),
    ("والربوا", "والربا"),
    ("مناه", "منوه"),
    # Common Uthmani proper names & words with optional alef/ya/waw
    ("ابرهيم", "ابراهيم", "ابرهم"),
    ("اسمعيل", "اسماعيل"),
    ("اسحق", "اسحاق"),
    ("سليمن", "سليمان"),
    ("هرون", "هارون"),
    ("داود", "داوود"),
    ("لقمن", "لقمان"),
    ("عمرن", "عمران"),
    ("الشيطن", "الشيطان"),
    ("شيطن", "شيطان"),
    ("السموت", "السماوات", "السموات"),
    ("سموت", "سماوات", "سموات"),
    ("العلمين", "العالمين"),
    ("قرءان", "قران"),
    ("القرءان", "القران"),
    ("بقرءان", "بقران"),
    ("لقرءان", "لقران"),
    ("رءوف", "رووف", "رؤوف"),
    ("شيء", "شي", "شيئ"),
    ("ملا", "ملاء"),
    ("ملائكته", "ملئكته", "ملايكته", "مليكته"),
    ("الملائكه", "الملئكه", "الملايكه", "المليكه"),
    ("ساء", "سا"),
    ("جاء", "جا"),
    ("شاء", "شا"),
    ("النبيين", "النبين"),
    ("الاميين", "الامين"),
    ("مائه", "مئه", "ميه", "مايه"),
    ("مائتين", "مئتين", "ميتين", "مايتين"),
    ("لاذبحنه", "لااذبحنه"),
    ("بايد", "باييد"),
    ("ساوريكم", "ساريكم"),
    ("بصطه", "بسطه"),
    ("يبصط", "يبسط"),
    ("المصيطرون", "المسيطرون"),
    ("بمصيطر", "بمسيطر"),
    # Vocative ya + ayyuha (single-word normalized forms)
    ("يايها", "ياايها"),
    ("يادم", "ياادم"),
    ("يااهل", "ياهل"),
    ("يبني", "يابني"),
    ("يقوم", "ياقوم"),
    ("يموسي", "ياموسي"),
    ("يمريم", "يامريم"),
    ("يابت", "ياابت"),
    ("يعباد", "ياعباد"),
    ("يونساء", "يانسا"),
    # Silent trailing alef / hamza nuances
    ("لكنا", "لكن"),
    ("الظنونا", "الظنون"),
    ("الرسولا", "الرسول"),
    ("السبيلا", "السبيل"),
    ("قواريرا", "قوارير"),
    ("سلاسلا", "سلاسل"),
    # Uthmani single-lam for Al-Layl (ٱلَّيْل -> اليل vs Imla'i الليل)
    ("اليل", "الليل"),
    ("واليل", "والليل"),
    ("باليل", "بالليل"),
    ("فاليل", "فالليل"),
    ("اللاتي", "التي"),
    ("اللاي", "اللايي", "اللائي"),
)

_EQUIV_MAP: dict[str, frozenset[str]] = {}
for _group in _UTHMANI_IMLAI_GROUPS:
    _gset = frozenset(_group)
    for _item in _group:
        if _item in _EQUIV_MAP:
            _EQUIV_MAP[_item] = _EQUIV_MAP[_item] | _gset
        else:
            _EQUIV_MAP[_item] = _gset


def is_arabic_base_letter(ch: str) -> bool:
    """Return True if ch is an Arabic base letter (excluding tatweel and diacritics)."""
    code = ord(ch)
    return (
        (0x0621 <= code <= 0x063A)
        or (0x0641 <= code <= 0x064A)
        or code == 0x0671  # alef wasla
    )


def has_arabic_letters(token: str) -> bool:
    """Return True if token contains at least one Arabic base letter."""
    return any(is_arabic_base_letter(ch) for ch in token)


def has_waqf_mark(token: str) -> bool:
    """Return True if token contains a Quranic waqf/pause mark."""
    return any(ch in WAQF_MARKS for ch in token)


def _unify_letters(text: str) -> str:
    """Unify Arabic letter orthographic variants for Layer 1 word comparison."""
    out: list[str] = []
    for ch in text:
        if ch in ("أ", "إ", "آ", ALEF_WASLA):
            out.append("ا")
        elif ch == "ى":
            out.append("ي")
        elif ch == "ة":
            out.append("ه")
        elif ch == "ؤ":
            out.append("و")
        elif ch == "ئ":
            out.append("ي")
        elif is_arabic_base_letter(ch):
            out.append(ch)
    return "".join(out)


def _strip_silent_rounded_zero_letters(word: str) -> str:
    """Remove Uthmani silent letters marked with U+06DF (small high rounded zero),
    except standard plural waw-alef endings (`وا`) which Imla'i keeps."""
    chars = list(word)
    out: list[str] = []
    n = len(chars)
    i = 0
    while i < n:
        ch = chars[i]
        # Look ahead for U+06DF attached to this base letter
        if i + 1 < n and chars[i + 1] == ROUNDED_ZERO:
            # Keep final plural alef after waw (e.g. قَالُو۟ا -> قالوا)
            is_final_plural_alef = (
                ch == "ا"
                and i > 0
                and any(c == "و" for c in out[-1:])
                and not any(is_arabic_base_letter(c) for c in chars[i + 2 :])
            )
            if is_final_plural_alef:
                out.append(ch)
            # Otherwise drop the silent Uthmani carrier letter (e.g. أُو۟لَٰٓئِكَ -> ألئك, مِا۟ئَة -> مئة)
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _expand_uthmani_phonetic(word: str) -> str:
    """Expand Uthmani dagger alef (U+0670), waw+dagger-alef, and internal small yeh
    into their phonetic Imla'i base-letter equivalents."""
    # First handle trailing silat-ha small waw/yeh (لَهُۥ, بِهِۦ): strip them at word end
    cleaned = word.replace(TATWEEL, "")
    chars = list(cleaned)
    out: list[str] = []
    n = len(chars)
    i = 0
    while i < n:
        ch = chars[i]
        # Check if a letter is followed (possibly after tashkeel/maddah) by DAGGER_ALEF
        if ch == "و":
            # Look ahead through diacritics to see if dagger alef is attached directly to waw
            j = i + 1
            found_dagger = False
            while j < n and not is_arabic_base_letter(chars[j]):
                if chars[j] == DAGGER_ALEF:
                    found_dagger = True
                    break
                j += 1
            if found_dagger:
                # Uthmani وٰ (الصلوة, الزكوة, الحيوة, الربوا) -> ا
                out.append("ا")
                i = j + 1
                continue
        if ch == "ى":
            j = i + 1
            found_dagger = False
            while j < n and not is_arabic_base_letter(chars[j]):
                if chars[j] == DAGGER_ALEF:
                    found_dagger = True
                    break
                j += 1
            if found_dagger:
                # Mid-word ىٰ (تَقْوَىٰهَا -> تقواها) becomes ا; word-final ىٰ (مُوسَىٰ) stays ى
                has_more_letters = any(is_arabic_base_letter(c) for c in chars[j + 1 :])
                out.append("ا" if has_more_letters else "ى")
                i = j + 1
                continue
        if ch == DAGGER_ALEF:
            # Avoid doubling if previous base letter was already alef
            if not out or out[-1] not in ("ا", "أ", "إ", "آ", ALEF_WASLA):
                out.append("ا")
            i += 1
            continue
        if ch == SMALL_YEH:
            # Internal small yeh (إِبْرَٰهِۦمَ) is pronounced ي; final small yeh (بِهِۦ) is silat ha
            has_more_letters = any(is_arabic_base_letter(c) for c in chars[i + 1 :])
            if has_more_letters:
                out.append("ي")
            i += 1
            continue
        if ch == SMALL_WAW:
            # Internal small waw (دَاوُۥدَ) is pronounced و; final small waw (لَهُۥ) is silat ha
            has_more_letters = any(is_arabic_base_letter(c) for c in chars[i + 1 :])
            if has_more_letters:
                out.append("و")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


@lru_cache(maxsize=65536)
def normalize_word(word: str) -> str:
    """Return primary normalized skeleton for a single Arabic/Uthmani word."""
    w = NON_ARABIC_NOISE_RE.sub("", word)
    if not w:
        return ""
    expanded = _expand_uthmani_phonetic(w)
    return _unify_letters(expanded)


@lru_cache(maxsize=65536)
def word_norm_forms(word: str) -> frozenset[str]:
    """Return the set of acceptable Layer 1 normalized skeletons for a word.

    Handles Uthmani vs Imla'i orthographic variations without collapsing genuinely
    different Arabic words (e.g., مَلِكِ without dagger alef will NOT match مَالِكِ).
    """
    w = NON_ARABIC_NOISE_RE.sub("", word)
    if not w:
        return frozenset()

    forms: set[str] = set()

    # 1. Primary phonetic Uthmani->Imla'i expansion (handles مَٰلِكِ -> مالك, الصَّلَوٰة -> الصلاه)
    expanded = _expand_uthmani_phonetic(w)
    primary = _unify_letters(expanded)
    if primary:
        forms.add(primary)

    # 2. Handle Uthmani medial hamza-on-tatweel (ـٔ = U+0640 + U+0654, e.g.
    #    بِٱلْـَٔاخِرَةِ -> بالاخرة, شَيْـًٔا -> شيئا, تَسْـَٔلُوا۟ -> تسالوا, يَـُٔودُهُۥ -> يئوده/يؤوده)
    if HAMZA_ABOVE in w:
        # Case A: ـٔ followed by vowel + alef (e.g. ـَٔا in الآخرة / بآياتنا) -> single alef (already in primary!)
        # Case B: standalone ـٔ acting as hamza seat (ئ -> ي, ؤ -> و, أ -> ا, or ء)
        for seat in ("ي", "و", "ا", "ء"):
            w_sub = re.sub(r"\u0640?\u0654", seat, w)
            # Collapse double alef produced when seat='ا' before 'ا' (ـَٔا -> اا -> ا)
            f_sub = _unify_letters(_expand_uthmani_phonetic(w_sub))
            if f_sub:
                forms.add(f_sub)
                if "اا" in f_sub:
                    forms.add(f_sub.replace("اا", "ا"))
            if ROUNDED_ZERO in w_sub:
                f_sub_ns = _unify_letters(_expand_uthmani_phonetic(_strip_silent_rounded_zero_letters(w_sub)))
                if f_sub_ns:
                    forms.add(f_sub_ns)

    # 3. If word had silent rounded-zero carrier letters (أُو۟لَٰٓئِكَ, مِا۟ئَة, لِشَا۟ىْءٍ)
    if ROUNDED_ZERO in w:
        no_silent = _strip_silent_rounded_zero_letters(w)
        f_ns_exp = _unify_letters(_expand_uthmani_phonetic(no_silent))
        if f_ns_exp:
            forms.add(f_ns_exp)
        f_ns_raw = _unify_letters(no_silent)
        if f_ns_raw:
            forms.add(f_ns_raw)

    # 3. Handle standalone hamza variants (شَيْءٍ / شئ, السَّمَاءِ, قُرْءَان / قرآن, مُؤْمِنُون)
    if "ء" in primary:
        # e.g. قرءان -> قران, شيء -> شي, رءوف -> روف (handled via equiv too)
        no_hamza = primary.replace("ء", "")
        # Only drop standalone hamza when surrounded by alef/ya/waw or word-initial/medial hamza before alef
        if "ءا" in primary:
            forms.add(primary.replace("ءا", "ا"))
        if primary.endswith("يء"):
            forms.add(primary[:-1])
        if primary.startswith("ءا"):
            forms.add("ا" + primary[2:])
        if "ءي" in primary:
            forms.add(primary.replace("ءي", "ي"))
        if "ءو" in primary:
            forms.add(primary.replace("ءو", "و"))
        # Word-final hamza after alef (سماء / سما) — keep hamza required unless explicitly in equiv
        if not no_hamza:
            forms.add(primary)

    # 4. Also check plain stripped form ONLY for looking up explicit Uthmani<->Imla'i dictionary
    raw_stripped = _unify_letters(w)
    if raw_stripped in _EQUIV_MAP:
        forms.update(_EQUIV_MAP[raw_stripped])

    # 5. Expand all collected forms through the curated Uthmani<->Imla'i equivalence table
    extra_forms: set[str] = set()
    for f in list(forms):
        if f in _EQUIV_MAP:
            extra_forms.update(_EQUIV_MAP[f])
        # Handle prefix و / ف / ب / ل / ك attached to known Uthmani words (e.g., وَٱلرَّحْمَٰنِ, وَٱلصَّلَوٰةَ)
        if len(f) >= 4 and f[0] in ("و", "ف", "ب", "ل", "ك"):
            tail = f[1:]
            if tail in _EQUIV_MAP:
                for eq in _EQUIV_MAP[tail]:
                    extra_forms.add(f[0] + eq)
        if len(f) >= 5 and f[:2] in ("وب", "ول", "وك", "فب", "فل", "فك"):
            tail = f[2:]
            if tail in _EQUIV_MAP:
                for eq in _EQUIV_MAP[tail]:
                    extra_forms.add(f[:2] + eq)
    forms.update(extra_forms)

    # 6. Handle Uthmani joined vocative يَٰ + word vs Imla'i يَا + word (e.g. يَٰٓأَيُّهَا -> يايها / ياايها)
    if w.startswith("ي") and DAGGER_ALEF in w[:5]:
        # Already produced ياا... in primary; also allow يا... without double alef
        if primary.startswith("ياا"):
            forms.add("يا" + primary[3:])

    return frozenset(f for f in forms if f)


def words_match(expected_word: str, actual_word: str) -> bool:
    """Return True if expected_word and actual_word match under Layer 1 rules."""
    f_exp = word_norm_forms(expected_word)
    f_act = word_norm_forms(actual_word)
    if not f_exp or not f_act:
        return False
    return bool(f_exp & f_act)


def normalized_char_similarity(word_a: str, word_b: str) -> float:
    """Normalized Levenshtein similarity in [0.0, 1.0] between primary word skeletons."""
    a = normalize_word(word_a)
    b = normalize_word(word_b)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    prev = list(range(lb + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i] + [0] * lb
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    dist = prev[lb]
    return 1.0 - (dist / max(la, lb))


@dataclass(frozen=True)
class ReferenceWord:
    text: str
    surah: int
    ayah: int
    word_index: int
    is_ayah_end: bool
    followed_by_waqf: bool
    norm: str
    norm_forms: frozenset[str]
    word_index_in_ayah: int = 0


def tokenize_reference_ayat(ayat: list) -> list[ReferenceWord]:
    """Tokenize Tanzil Ayah objects into clean ReferenceWord items, stripping standalone waqf signs
    while preserving ayah-end and waqf-pause metadata for Layer 2 diacritic handling."""
    words: list[ReferenceWord] = []
    global_idx = 0
    for ayah in ayat:
        raw_tokens = ayah.text.split()
        ayah_words: list[tuple[str, bool]] = []
        for tok in raw_tokens:
            if not has_arabic_letters(tok):
                # Standalone waqf sign (ۖ ۗ ۚ ۞ ۩ etc.) — attach pause flag to previous word
                if ayah_words and has_waqf_mark(tok):
                    prev_text, _ = ayah_words[-1]
                    ayah_words[-1] = (prev_text, True)
                continue
            inline_waqf = has_waqf_mark(tok)
            # Clean any trailing/attached waqf or ornament marks from display?
            # Keep display faithful to Tanzil verbatim text (only strip standalone rub/sajdah if needed)
            ayah_words.append((tok, inline_waqf))

        for idx_in_ayah, (w_text, waqf_flag) in enumerate(ayah_words):
            is_end = idx_in_ayah == len(ayah_words) - 1
            words.append(
                ReferenceWord(
                    text=w_text,
                    surah=ayah.surah,
                    ayah=ayah.ayah,
                    word_index=global_idx,
                    is_ayah_end=is_end,
                    followed_by_waqf=waqf_flag,
                    norm=normalize_word(w_text),
                    norm_forms=word_norm_forms(w_text),
                    word_index_in_ayah=idx_in_ayah,
                )
            )
            global_idx += 1
    return words


def tokenize_plain_text(text: str) -> list[str]:
    """Split arbitrary Arabic text into non-empty tokens containing Arabic letters."""
    return [tok for tok in text.split() if has_arabic_letters(tok)]


@dataclass(frozen=True)
class LetterCluster:
    base: str  # Unified base letter for alignment
    raw_base: str  # Original Arabic letter for user display
    vowel: str  # One of VOWEL_MARKS or ""
    shadda: bool


def extract_letter_clusters(word: str) -> list[LetterCluster]:
    """Parse an Arabic/Uthmani word into aligned (base_letter, vowel, shadda) clusters
    suitable for Layer 2 letter-by-letter diacritic comparison."""
    w = NON_ARABIC_NOISE_RE.sub("", word)
    w = w.replace(TATWEEL, "").replace(UTHMANI_SUKUN, SUKUN)
    # Remove silent rounded-zero carriers (except trailing plural alef)
    if ROUNDED_ZERO in w:
        w = _strip_silent_rounded_zero_letters(w)

    clusters: list[LetterCluster] = []
    n = len(w)
    i = 0
    while i < n:
        ch = w[i]
        # Handle Uthmani medial hamza-on-tatweel (ـٔ) with attached vowel (e.g. يَـُٔودُهُۥ)
        if ch == HAMZA_ABOVE:
            vowel = ""
            shadda = False
            j = i + 1
            while j < n and not is_arabic_base_letter(w[j]) and w[j] != HAMZA_ABOVE:
                if w[j] == SHADDA:
                    shadda = True
                elif w[j] in VOWEL_MARKS:
                    vowel = w[j]
                j += 1
            # If followed immediately by alef (ـَٔا -> آ), let the alef represent it without extra vowel mismatch
            if j < n and w[j] == "ا":
                clusters.append(LetterCluster(base="ا", raw_base="آ", vowel="", shadda=shadda))
                # skip following alef and its marks
                k = j + 1
                while k < n and not is_arabic_base_letter(w[k]) and w[k] != HAMZA_ABOVE:
                    k += 1
                i = k
            else:
                clusters.append(LetterCluster(base="ا", raw_base="ء", vowel=vowel, shadda=shadda))
                i = j
            continue
        if is_arabic_base_letter(ch):
            raw_base = ch
            vowel = ""
            shadda = False
            has_dagger_alef = False
            j = i + 1
            while j < n and not is_arabic_base_letter(w[j]) and w[j] != HAMZA_ABOVE:
                m = w[j]
                if m == SHADDA:
                    shadda = True
                elif m in VOWEL_MARKS:
                    vowel = m
                elif m == DAGGER_ALEF:
                    has_dagger_alef = True
                j += 1

            # Special Uthmani وٰ (الصلوة -> الصلاة): treat base as ا with no vowel
            if raw_base == "و" and has_dagger_alef:
                clusters.append(LetterCluster(base="ا", raw_base="ا", vowel="", shadda=False))
                i = j
                continue

            # Special Uthmani ىٰ mid-word vs end-word
            if raw_base == "ى" and has_dagger_alef:
                has_more = any(is_arabic_base_letter(c) for c in w[j:])
                b_char = "ا" if has_more else "ي"
                clusters.append(LetterCluster(base=b_char, raw_base=raw_base, vowel="", shadda=False))
                i = j
                continue

            unified = _unify_letters(raw_base)
            if unified:
                clusters.append(
                    LetterCluster(
                        base=unified,
                        raw_base=raw_base,
                        vowel=vowel,
                        shadda=shadda,
                    )
                )
            # If dagger alef followed a consonant (e.g. مَٰلِكِ), emit a virtual madd alef cluster
            if has_dagger_alef and unified != "ا":
                clusters.append(LetterCluster(base="ا", raw_base="ا", vowel="", shadda=False))

            # Handle internal small yeh / small waw as madd letters
            for k in range(i + 1, j):
                if w[k] == SMALL_YEH and any(is_arabic_base_letter(c) for c in w[j:]):
                    clusters.append(LetterCluster(base="ي", raw_base="ي", vowel="", shadda=False))
                elif w[k] == SMALL_WAW and any(is_arabic_base_letter(c) for c in w[j:]):
                    clusters.append(LetterCluster(base="و", raw_base="و", vowel="", shadda=False))

            i = j
        else:
            i += 1
    return clusters
