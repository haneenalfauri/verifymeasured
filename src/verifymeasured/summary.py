"""Checks on reported summary statistics (means, SDs, sample sizes).

GRIM (Brown & Heathers, 2016)
    For whole-number data (counts, Likert items), a mean of n values must equal
    some whole-number total divided by n. With n = 25, a mean of 3.48 is possible
    (87 / 25) but 3.47 is not. Multi-item scales use n x items.

GRIMMER (Anaya, 2016)
    The same idea for the SD: for whole-number data the sum of squares is a whole
    number with the same parity (odd/even) as the total. Some mean/SD pairs are
    impossible even when the mean alone passes GRIM. Only for single items.

SD similarity (Simonsohn, 2013)
    Real groups vary by chance, so their SDs differ by chance too. If several groups
    have SDs that are much more alike than sampling allows, the data may not be real.
    The test compares the spread of the reported SDs with simulated spreads for
    normally distributed data with the same sample sizes and a common SD.

All three assume the numbers are reported exactly as printed, so give them as text
(CSV) to keep trailing zeros: "3.50" has two decimals, 3.5 has one.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import numpy as np
import pandas as pd

from .findings import Finding


def decimals_in(text: str) -> int:
    t = str(text).strip()
    try:
        exp = Decimal(t).as_tuple().exponent
    except InvalidOperation:
        raise ValueError(f"{text!r} is not a number")
    return max(0, -int(exp))


@dataclass
class GrimResult:
    status: str        # "consistent", "inconsistent" or "not testable"
    totals: list[int]  # whole-number totals that give the reported mean


def grim(mean: str, n: int, items: int = 1) -> GrimResult:
    m = float(mean)
    d = decimals_in(mean)
    N = n * items
    if N <= 0:
        raise ValueError("n and items must be positive")
    h = 0.5 * 10.0 ** -d
    lo, hi = math.floor((m - h) * N), math.ceil((m + h) * N)
    totals = [t for t in range(lo, hi + 1) if abs(t / N - m) <= h + 1e-9]
    if N >= 10 ** d:
        return GrimResult("not testable", totals)
    return GrimResult("consistent" if totals else "inconsistent", totals)


def grimmer(mean: str, sd: str, n: int) -> str:
    """'consistent', 'inconsistent' or 'not testable' for single-item whole-number data."""
    g = grim(mean, n, 1)
    if g.status == "inconsistent":
        return "inconsistent"
    if n < 2:
        return "not testable"
    s = float(sd)
    h = 0.5 * 10.0 ** -decimals_in(sd)
    s_lo, s_hi = max(0.0, s - h), s + h
    widths, possible = [], False
    for T in g.totals:
        # sample SD: sd^2 = (S - T^2/n) / (n - 1), S = sum of squares, a whole number
        S_lo = (n - 1) * s_lo ** 2 + T * T / n
        S_hi = (n - 1) * s_hi ** 2 + T * T / n
        widths.append(S_hi - S_lo)
        first = math.ceil(S_lo - 1e-9)
        if first % 2 != T % 2:  # x^2 and x are both odd or both even, so S and T match
            first += 1
        if first <= S_hi + 1e-9:
            possible = True
    if widths and min(widths) >= 2:
        return "not testable"  # every whole-number S of the right parity fits
    return "consistent" if possible else "inconsistent"


def sd_similarity_p(sds, ns, decimals: int | None = None, sims: int = 100_000,
                    seed: int = 20131) -> float:
    """Chance that real groups would have SDs at least this alike (Simonsohn 2013)."""
    sds = np.asarray(sds, dtype=float)
    ns = np.asarray(ns, dtype=float)
    k = len(sds)
    if k < 3:
        raise ValueError("need at least 3 groups")
    pooled = math.sqrt(float(np.sum((ns - 1) * sds ** 2) / np.sum(ns - 1)))
    observed = float(np.std(sds, ddof=1))
    rng = np.random.default_rng(seed)  # fixed seed so results are reproducible
    df = ns - 1
    sim = pooled * np.sqrt(rng.chisquare(df, size=(sims, k)) / df)
    if decimals is not None:
        sim = np.round(sim, decimals)
    spread = np.std(sim, axis=1, ddof=1)
    return float((np.sum(spread <= observed + 1e-12) + 1) / (sims + 1))


def sd_plot(labels, sds, ns) -> dict:
    """Each SD with the range 95% of real samples of that size would fall in."""
    from scipy.stats import chi2
    sds, ns = np.asarray(sds, float), np.asarray(ns, float)
    pooled = math.sqrt(float(np.sum((ns - 1) * sds ** 2) / np.sum(ns - 1)))
    bands = [[pooled * math.sqrt(chi2.ppf(q, n - 1) / (n - 1)) for q in (0.025, 0.975)] for n in ns]
    return {"type": "sds", "labels": [str(x) for x in labels], "sds": sds.tolist(),
            "ns": [int(n) for n in ns], "pooled": pooled, "bands": bands}


# ---------------------------------------------------------------- table input

def _find_col(df: pd.DataFrame, *names):
    low = {c.strip().lower(): c for c in df.columns}
    for n in names:
        if n in low:
            return low[n]
    return None


def load_table(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        df = pd.read_excel(path, dtype=str)
    else:
        from .io import sniff_delimiter
        df = pd.read_csv(path, dtype=str, sep=sniff_delimiter(path), engine="python")
    df.columns = [str(c) for c in df.columns]
    return df


TRUE = {"yes", "y", "true", "1", "x"}


def check_table(path: str | Path, sd_alpha: float = 0.01,
                whole_numbers: bool = False) -> list[Finding]:
    """Run GRIM, GRIMMER and SD similarity on a table of reported statistics.

    Columns (any order, case ignored): mean, n, and optionally sd, items, label,
    group, whole. GRIM and GRIMMER only run on rows marked whole = yes (or on every
    row with whole_numbers=True), because they are only valid for whole-number data.
    Rows sharing a group are tested together for SD similarity; without a group
    column all rows are one set.
    """
    df = load_table(path)
    c_mean, c_n = _find_col(df, "mean", "m", "average"), _find_col(df, "n", "sample size")
    c_sd = _find_col(df, "sd", "std", "standard deviation")
    c_items, c_label = _find_col(df, "items", "k"), _find_col(df, "label", "name", "variable", "row")
    c_group = _find_col(df, "group", "set", "table")
    c_whole = _find_col(df, "whole", "whole numbers", "whole_numbers", "integer", "integers")
    if c_mean is None or c_n is None:
        raise SystemExit(f"{Path(path).name}: needs at least 'mean' and 'n' columns")
    name = Path(path).name
    out: list[Finding] = []
    rows = []
    for i, r in df.iterrows():
        if pd.isna(r[c_mean]) or pd.isna(r[c_n]):
            continue
        label = str(r[c_label]) if c_label and not pd.isna(r[c_label]) else f"row {i + 2}"
        n = int(float(r[c_n]))
        items = int(float(r[c_items])) if c_items and not pd.isna(r[c_items]) else 1
        mean = str(r[c_mean]).strip()
        sd = str(r[c_sd]).strip() if c_sd and not pd.isna(r[c_sd]) else None
        whole = whole_numbers or (c_whole is not None and not pd.isna(r[c_whole])
                                  and str(r[c_whole]).strip().lower() in TRUE)
        g = grim(mean, n, items)
        if not whole:
            pass
        elif g.status == "inconsistent":
            out.append(Finding(
                "GRIM", f"{name} > {label}",
                f"mean {mean} is impossible for whole-number data with n = {n}"
                + (f" and {items} items" if items > 1 else ""),
                details=[f"nearest possible means: {_nearest(mean, n * items)}"],
                note="check that n is the number actually analysed (dropouts, missing values)"))
        elif sd is not None and items == 1 and grimmer(mean, sd, n) == "inconsistent":
            out.append(Finding(
                "GRIMMER", f"{name} > {label}",
                f"SD {sd} is impossible with mean {mean} for whole-number data with n = {n}",
                note="check whether the SD is really a standard error, or a population SD"))
        if sd is not None:
            group = str(r[c_group]) if c_group and not pd.isna(r[c_group]) else "all rows"
            rows.append((group, label, float(sd), n, sd))
    groups = {}
    for g, label, s, n, text in rows:
        groups.setdefault(g, []).append((label, s, n, text))
    for g, members in groups.items():
        if len(members) < 3:
            continue
        sds = [m[1] for m in members]
        ns = [m[2] for m in members]
        dec = max(decimals_in(m[3]) for m in members)
        p = sd_similarity_p(sds, ns, dec)
        if p < sd_alpha:
            out.append(Finding(
                "similar-SDs", f"{name} > {g}",
                f"the {len(members)} SDs are more alike than real groups usually are",
                details=["SDs: " + ", ".join(f"{m[0]} {m[3]} (n={m[2]})" for m in members)],
                strength=f"p = {p:.2g} (chance real data would give SDs this alike)",
                note="assumes the groups measure the same thing on the same scale and "
                     "are roughly normal; one table of similar SDs is not proof on its own",
                plot=sd_plot([m[0] for m in members], sds, ns),
                level="moderate" if p < 0.001 else "weak"))
    return out


def _nearest(mean: str, N: int) -> str:
    d = decimals_in(mean)
    m = float(mean)
    t = round(m * N)
    cands = sorted({round(k / N, d) for k in (t - 1, t, t + 1)})
    return ", ".join(f"{c:.{d}f}" for c in cands)
