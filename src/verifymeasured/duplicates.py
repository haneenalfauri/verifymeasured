"""Find runs of values that appear twice: copied exactly, or copied and shifted.

Copy-pasting a block of real measurements to make extra subjects, trials or
conditions leaves the same run of values in two places. A shifted copy
(every value plus a constant) leaves the same run of *differences*.

Each candidate run gets a rough chance of appearing twice by accident, built from
how common each of its values (or differences) is in the column, and adjusted for the
number of places searched. Runs made of very common values, such as 0, 1, 1, 0 in
a column of scores, are not reported, and neither are evenly spaced runs like
time points or doses (1, 2, 3, 4, ...).
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict

import numpy as np

from .findings import Finding, chance_text, level_from_chance
from .matcher import Series, decimals_of


def _keys(x: np.ndarray, dec: int | None) -> list:
    d = 10 if dec is None else dec
    return [round(float(v), d) for v in x]


def _evenly_spaced(win) -> bool:
    diffs = np.diff(np.asarray(win, dtype=float))
    return bool(np.allclose(diffs, diffs[0], rtol=0, atol=1e-9 * max(1.0, abs(diffs[0]))))


def _find(seqs: list[list], min_len: int, max_occ: int):
    """Return {(a, b, shift): [start positions in a]} for repeated windows."""
    index = defaultdict(list)
    for si, seq in enumerate(seqs):
        for p in range(len(seq) - min_len + 1):
            win = tuple(seq[p:p + min_len])
            if len(set(win)) <= 1:
                continue
            index[win].append((si, p))
    diag = defaultdict(list)
    for win, occ in index.items():
        if len(occ) < 2 or len(occ) > max_occ:
            continue
        for i in range(len(occ)):
            for j in range(i + 1, len(occ)):
                (sa, pa), (sb, pb) = occ[i], occ[j]
                if sa == sb and pb - pa < min_len:
                    continue  # overlapping: a repeating pattern, not a copy
                diag[(sa, sb, pb - pa)].append(pa)
    return diag


def _runs(starts: list[int], min_len: int):
    starts = sorted(set(starts))
    run_s = prev = starts[0]
    for p in starts[1:]:
        if p != prev + 1:
            yield run_s, prev + min_len
            run_s = p
        prev = p
    yield run_s, prev + min_len


def _window(s: Series, lo: int, hi: int, pad: int = 25) -> dict:
    w0, w1 = max(0, lo - pad), min(len(s.values), hi + 1 + pad)
    return {"name": s.name, "values": [float(v) for v in s.values[w0:w1]],
            "locations": [str(x) for x in s.locations[w0:w1]],
            "run": [lo - w0, hi - w0]}


def find_duplicates(series: list[Series], min_len: int = 6,
                    max_log10_chance: float = -3.0) -> list[Finding]:
    """Look for repeated runs across all column series from one file."""
    cols = [s for s in series if s.kind == "column" and len(s.values) >= min_len]
    if not cols:
        return []
    decs = [decimals_of(s.values) for s in cols]
    vals = [_keys(s.values, d) for s, d in zip(cols, decs)]
    diffs = [_keys(np.diff(s.values), d) for s, d in zip(cols, decs)]

    findings: list[Finding] = []
    exact_regions = set()
    total = sum(len(v) for v in vals)
    n_windows = max(1, total - len(cols) * (min_len - 1))
    search = math.log10(max(1.0, n_windows ** 2 / 2))

    for mode, seqs, L in (("exact", vals, min_len), ("shifted", diffs, min_len - 1)):
        # how common each value is in its own column: a 3 is common in a 1-7 score column
        counts = [Counter(seq) for seq in seqs]
        diag = _find(seqs, L, max_occ=20)
        for (sa, sb, delta), starts in diag.items():
            for start, end in _runs(starts, L):
                run = seqs[sa][start:end]
                if _evenly_spaced(cols[sa].values[start:end + (1 if mode == "shifted" else 0)]):
                    continue
                n_vals = len(run) + (1 if mode == "shifted" else 0)
                # chance that the second column happens to hold this run of values
                cb, nb = counts[sb], len(seqs[sb])
                log10_p = sum(math.log10(max(cb[k], 1) / nb) for k in run) + search
                if log10_p > max_log10_chance:
                    continue
                a_lo, a_hi = start, start + n_vals - 1
                b_lo, b_hi = start + delta, start + delta + n_vals - 1
                if mode == "shifted":
                    if (sa, sb, delta, a_lo) in exact_regions:
                        continue
                    shift = cols[sb].values[b_lo] - cols[sa].values[a_lo]
                    if abs(shift) < 1e-12:
                        continue
                else:
                    exact_regions.update((sa, sb, delta, a_lo + k) for k in range(n_vals))
                A, B = cols[sa], cols[sb]
                whole = a_lo == 0 and a_hi == len(A.values) - 1 and \
                    b_lo == 0 and b_hi == len(B.values) - 1
                what = "copied" if mode == "exact" else f"copied with every value shifted by {shift:+.6g}"
                findings.append(Finding(
                    check="duplicate-run",
                    where=A.source,
                    summary=f"{n_vals} values in a row appear twice ({what})",
                    details=[f"{A.name}: {A.locations[a_lo]} to {A.locations[a_hi]}",
                             f"{B.name}: {B.locations[b_lo]} to {B.locations[b_hi]}"],
                    strength=chance_text(log10_p),
                    note=("the whole column is repeated; source data often shows the same "
                          "data in two panels, which is fine if the figures say so")
                    if whole else "",
                    level="weak" if whole else level_from_chance(log10_p),
                    plot={"type": "duplicate",
                          "panels": [_window(A, a_lo, a_hi), _window(B, b_lo, b_hi)]}))
    return findings
