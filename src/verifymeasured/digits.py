"""Last-digit test.

When measurements are recorded more precisely than their natural spread, the
final recorded digit is essentially noise, so each digit 0-9 turns up about equally
often. Numbers typed in by hand rarely look like that: people favour some digits
(often 0 and 5) and avoid others. Numbers that are *too* evenly spread can also be
a warning sign.

The test only runs on columns where it is meaningful: enough values, a fixed number
of decimals, and a spread of at least 20 steps of the last digit. If every value
is a multiple of the same step (a 0.5 s time grid, an instrument reading in steps
of 5), digits are counted in units of that step. Columns that go up in equal steps
(time axes, IDs) are skipped.
"""

from __future__ import annotations

import numpy as np
from scipy.stats import chi2

from .findings import Finding
from .matcher import Series, decimals_of

MIN_VALUES = 50
MIN_SPREAD_STEPS = 20


def is_grid(x: np.ndarray) -> bool:
    """Time axes, doses in order, IDs: most consecutive differences are the same step."""
    diffs = np.round(np.diff(x), 9)
    if len(diffs) == 0:
        return False
    _, counts = np.unique(diffs, return_counts=True)
    return counts.max() >= 0.8 * len(diffs)


def last_digits(x: np.ndarray):
    if is_grid(x):
        return None, None
    d = decimals_of(x)
    if d is None:
        return None, None
    units = np.abs(np.round(x * 10.0 ** d)).astype(np.int64)
    step = int(np.gcd.reduce(units)) if units.any() else 1
    if step > 1:
        # every value is a multiple of the same step (a time grid, or an instrument that
        # records in steps of 0.5 or 5): the step, not the person, sets the last digit
        units //= step
    if np.std(units) < MIN_SPREAD_STEPS:
        return None, d
    return units % 10, d


def digit_test(series: Series):
    """Return (counts, p_too_uneven, p_too_even, p_without_zeros) or None if not testable."""
    if series.kind != "column" or len(series.values) < MIN_VALUES:
        return None
    digits, _ = last_digits(series.values)
    if digits is None:
        return None
    counts = np.bincount(digits, minlength=10)
    n = counts.sum()
    stat = float(((counts - n / 10) ** 2 / (n / 10)).sum())
    c9 = counts[1:]
    stat9 = float(((c9 - c9.sum() / 9) ** 2 / (c9.sum() / 9)).sum())
    return counts, float(chi2.sf(stat, 9)), float(chi2.cdf(stat, 9)), float(chi2.sf(stat9, 8))


def find_digit_problems(series: list[Series], alpha: float = 0.001) -> list[Finding]:
    results = [(s, digit_test(s)) for s in series]
    results = [(s, r) for s, r in results if r is not None]
    if not results:
        return []
    cut = alpha / len(results)  # Bonferroni over the columns tested
    out = []
    for s, (counts, p_uneven, p_even, p_no0) in results:
        n = int(counts.sum())
        table = "  ".join(f"{d}:{c}" for d, c in enumerate(counts))
        if p_uneven < cut and p_no0 < cut:
            top = np.argsort(-counts)[:2]
            out.append(Finding(
                check="last-digit",
                where=s.name,
                summary=f"last digits are far from even across {n} values "
                        f"(most common: {top[0]} and {top[1]})",
                details=[f"counts by last digit  {table}"],
                strength=f"p = {p_uneven:.2g} (chance of digits this uneven in real "
                         "measurements; corrected for the number of columns tested)",
                note="values may have been rounded or typed by hand; check how they were recorded",
                plot={"type": "digits", "counts": [int(c) for c in counts]}))
        elif p_even < cut:
            out.append(Finding(
                check="last-digit",
                where=s.name,
                summary=f"last digits are more even than real data usually are ({n} values)",
                details=[f"counts by last digit  {table}"],
                strength=f"p = {p_even:.2g} (chance of digits this even in real measurements)",
                note="weaker evidence than uneven digits; look at this column together with other checks",
                level="weak",
                plot={"type": "digits", "counts": [int(c) for c in counts]}))
    return out
