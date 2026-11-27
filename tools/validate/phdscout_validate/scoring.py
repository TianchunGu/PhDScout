"""Score math: nine dimensions, frozen weights, no renormalization.

Formula (from 99-System/筛选与评分规则.md):
    dimension contribution = score / 5 * weight
    score_total = sum of contributions over non-empty dimensions,
                  scaled to full 100 (i.e. summed over the weights actually
                  used; unknown dimensions stay blank and contribute nothing).
"""

from __future__ import annotations

from .model import SCORE_DIMENSIONS, SCORE_WEIGHTS


def compute_score_total(data: dict) -> int | None:
    """Return mechanically computed score_total, or None if no dimension set.

    Defensive contract (V1.1 hardening): only legal non-empty dimensions
    (int 1..5) participate in score math. If any non-empty dimension is
    malformed (string / float / bool / out-of-range), the function returns
    None instead of crashing on `v / 5 * weight`; the caller keeps the
    root-cause SCORE001 finding and does NOT emit a misleading SCORE003
    based on an unreliable calculation. Values are never coerced.
    """
    total = 0.0
    any_set = False
    for dim in SCORE_DIMENSIONS:
        v = data.get(dim)
        if v is None or v == "":
            continue
        if not validate_single_score(v):
            return None
        any_set = True
        total += v / 5 * SCORE_WEIGHTS[dim]
    if not any_set:
        return None
    return round(total)


def validate_single_score(v) -> bool:
    """A single dimension score must be an integer 1..5, or None/blank."""
    if v is None:
        return True
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return 1 <= v <= 5
    if isinstance(v, float):
        return False  # floats not allowed
    return False  # strings not allowed
