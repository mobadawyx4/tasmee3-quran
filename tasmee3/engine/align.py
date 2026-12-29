"""Global dynamic-programming word aligner (Layer 1) with Uthmani 1-to-2 / 2-to-1 support."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from tasmee3.engine.normalize import (
    ReferenceWord,
    normalized_char_similarity,
    word_norm_forms,
)


@dataclass(frozen=True)
class ActualWord:
    text: str
    confidence: Optional[float] = None
    min_token_prob: Optional[float] = None


@dataclass(frozen=True)
class AlignmentOp:
    """Single aligned operation between expected reference words and actual recited words."""

    op: str  # "match" | "substitute" | "missing" | "extra"
    expected_indices: tuple[int, ...]
    actual_indices: tuple[int, ...]


def _pair_matches_single(word_a: str, word_b: str, single: str) -> bool:
    """Check whether joining word_a + word_b matches single under Layer 1 rules."""
    joined_forms = word_norm_forms(word_a + word_b)
    single_forms = word_norm_forms(single)
    if joined_forms & single_forms:
        return True
    # Also check Cartesian concatenation of normalized skeletons (e.g. يا + ايها -> ياايها)
    fa = word_norm_forms(word_a)
    fb = word_norm_forms(word_b)
    for a in fa:
        for b in fb:
            if (a + b) in single_forms:
                return True
            # Handle collapsed double alef across vocative boundary (يا + ايها -> يايها)
            if a.endswith("ا") and b.startswith("ا") and (a + b[1:]) in single_forms:
                return True
    return False


def align_words(
    expected: list[ReferenceWord],
    actual: list[ActualWord],
) -> list[AlignmentOp]:
    """Globally align expected reference words against actual transcribed words.

    Uses Needleman-Wunsch / Levenshtein dynamic programming with:
    - Exact match cost = 0.0
    - Similarity-weighted substitution cost in [1.05, 1.85] so visually/phonetically
      closer words prefer substitution over unrelated insert+delete pairs, while
      genuinely unrelated shifts prefer accurate missing/extra alignment.
    - Missing (delete) cost = 1.0
    - Extra (insert) cost = 1.0
    - 1-to-2 and 2-to-1 Uthmani split/merge exact match cost = 0.02 (handles
      يَـٰٓأَيُّهَا <-> يا أيها, فِيمَا <-> في ما, أَلَّا <-> أن لا, etc.)
    """
    m = len(expected)
    n = len(actual)

    if m == 0 and n == 0:
        return []
    if m == 0:
        return [AlignmentOp("extra", (), (j,)) for j in range(n)]
    if n == 0:
        return [AlignmentOp("missing", (i,), ()) for i in range(m)]

    INF = 1e9
    dp = [[INF] * (n + 1) for _ in range(m + 1)]
    # backpointer: (prev_i, prev_j, op_name)
    back: list[list[Optional[tuple[int, int, str]]]] = [
        [None] * (n + 1) for _ in range(m + 1)
    ]

    dp[0][0] = 0.0
    for i in range(1, m + 1):
        dp[i][0] = float(i)
        back[i][0] = (i - 1, 0, "missing")
    for j in range(1, n + 1):
        dp[0][j] = float(j)
        back[0][j] = (0, j - 1, "extra")

    # Precompute word match matrix and char similarities only where needed
    for i in range(1, m + 1):
        exp_w = expected[i - 1]
        for j in range(1, n + 1):
            act_w = actual[j - 1]

            # 1. Standard 1-to-1 match or substitution
            if bool(exp_w.norm_forms & word_norm_forms(act_w.text)):
                cand_cost = dp[i - 1][j - 1]
                if cand_cost < dp[i][j]:
                    dp[i][j] = cand_cost
                    back[i][j] = (i - 1, j - 1, "match")
            else:
                sim = normalized_char_similarity(exp_w.text, act_w.text)
                # Substitution cost < 2.0 (missing + extra = 2.0), favoring closer words
                sub_cost = 1.85 - (0.75 * sim)
                cand_cost = dp[i - 1][j - 1] + sub_cost
                if cand_cost < dp[i][j]:
                    dp[i][j] = cand_cost
                    back[i][j] = (i - 1, j - 1, "substitute")

            # 2. Missing expected word (deletion from reference)
            del_cost = dp[i - 1][j] + 1.0
            if del_cost < dp[i][j]:
                dp[i][j] = del_cost
                back[i][j] = (i - 1, j, "missing")

            # 3. Extra actual word (insertion in recitation)
            ins_cost = dp[i][j - 1] + 1.0
            if ins_cost < dp[i][j]:
                dp[i][j] = ins_cost
                back[i][j] = (i, j - 1, "extra")

            # 4. 1 expected word == 2 actual words joined (e.g. يَٰٓأَيُّهَا == يَا أَيُّهَا)
            if j >= 2:
                prev_act = actual[j - 2]
                if _pair_matches_single(prev_act.text, act_w.text, exp_w.text):
                    merge_cost = dp[i - 1][j - 2] + 0.02
                    if merge_cost < dp[i][j]:
                        dp[i][j] = merge_cost
                        back[i][j] = (i - 1, j - 2, "match")

            # 5. 2 expected words joined == 1 actual word (e.g. أَنْ لَا == أَلَّا / فِي مَا == فِيمَا)
            if i >= 2:
                prev_exp = expected[i - 2]
                if _pair_matches_single(prev_exp.text, exp_w.text, act_w.text):
                    split_cost = dp[i - 2][j - 1] + 0.02
                    if split_cost < dp[i][j]:
                        dp[i][j] = split_cost
                        back[i][j] = (i - 2, j - 1, "match")

    # Backtrack optimal alignment
    ops: list[AlignmentOp] = []
    i, j = m, n
    while i > 0 or j > 0:
        bp = back[i][j]
        assert bp is not None
        pi, pj, op_name = bp
        exp_indices = tuple(range(pi, i))
        act_indices = tuple(range(pj, j))
        ops.append(AlignmentOp(op=op_name, expected_indices=exp_indices, actual_indices=act_indices))
        i, j = pi, pj

    ops.reverse()
    return ops
