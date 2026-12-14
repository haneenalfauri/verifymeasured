"""Find runs of data values that equal ``a + b * stream`` for a known RNG stream.

How it works
------------
1. Index: every window of ``window`` consecutive stream values is reduced to its
   rank pattern (which value is smallest, next smallest, ...). The rank pattern
   does not change under any offset ``a`` or positive scale ``b``, and it does not
   change when values are rounded, unless two values nearly tie.
2. Lookup: each window of the data gets the same rank pattern (and the pattern of
   the negated data, for negative ``b``) and is looked up in the index.
3. Verify: each candidate is fitted by least squares; it is kept only if every
   value agrees with ``a + b * stream`` to within the data's rounding.
4. Extend: a kept candidate is grown forwards and backwards as far as the
   agreement holds, giving the full matching run.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from .streams import Stream


@dataclass
class Series:
    name: str            # e.g. "source.xlsx > Fig2 > column F (direction angles)"
    values: np.ndarray   # finite values only, in order
    locations: list      # where each value came from (row numbers, cells, indices)
    title: str = ""      # header text above the numbers, if any
    source: str = ""     # file (and sheet / variable) the series belongs to
    kind: str = "column" # "column", "row" or "flat"; rows and flat views repeat column values


@dataclass
class Match:
    series: str
    stream: str
    data_start: int      # 0-based index into Series.values
    stream_start: int    # 0-based index into the stream
    length: int
    offset: float        # a
    scale: float         # b
    first_location: object
    last_location: object
    max_residual: float
    tolerance: float
    log10_chance: float  # log10 of the chance of a coincidental match, look-elsewhere adjusted

    def describe(self) -> str:
        chance = ("< 1 in 10^%d" % int(-self.log10_chance)
                  if self.log10_chance < -1 else "not negligible, check by hand")
        sign = "+" if self.scale >= 0 else "-"
        return (
            f"MATCH  {self.series}\n"
            f"       {self.first_location} to {self.last_location} ({self.length} values in a row)\n"
            f"       = {self.offset:.6g} {sign} {abs(self.scale):.6g} x {self.stream}, "
            f"stream values {self.stream_start + 1} to {self.stream_start + self.length}\n"
            f"       largest misfit {self.max_residual:.2g} (rounding allows {self.tolerance:.2g}); "
            f"chance of a coincidence {chance}"
        )


def decimals_of(x: np.ndarray, max_dec: int = 12) -> int | None:
    """Smallest number of decimals the values are rounded to, or None if full precision."""
    scale = max(1.0, float(np.max(np.abs(x))))
    for d in range(0, max_dec + 1):
        if np.all(np.abs(x - np.round(x, d)) <= 1e-9 * scale + 10.0 ** -(d + 4)):
            return d
    return None


def tolerance_for(x: np.ndarray) -> float:
    d = decimals_of(x)
    scale = max(1.0, float(np.max(np.abs(x))))
    if d is None:
        return 1e-8 * scale
    return 0.75 * 10.0 ** -d + 1e-9 * scale


def _rank_codes(w: np.ndarray) -> np.ndarray:
    """Encode the rank pattern of each row of w (n, m) as one int64."""
    m = w.shape[1]
    ranks = np.argsort(np.argsort(w, axis=1, kind="stable"), axis=1, kind="stable")
    powers = (m ** np.arange(m)).astype(np.int64)
    return ranks.astype(np.int64) @ powers


class StreamIndex:
    def __init__(self, streams: list[Stream], window: int = 10):
        if not 4 <= window <= 18:
            raise ValueError("window must be between 4 and 18")
        self.streams = streams
        self.window = window
        codes, sid, pos = [], [], []
        for i, s in enumerate(streams):
            if len(s.values) < window:
                continue
            c = _rank_codes(sliding_window_view(s.values, window))
            codes.append(c)
            sid.append(np.full(len(c), i, dtype=np.int32))
            pos.append(np.arange(len(c), dtype=np.int32))
        self.codes = np.concatenate(codes)
        order = np.argsort(self.codes, kind="stable")
        self.codes = self.codes[order]
        self.sid = np.concatenate(sid)[order]
        self.pos = np.concatenate(pos)[order]
        self.total_positions = sum(len(s.values) for s in streams)

    def lookup(self, codes: np.ndarray):
        lo = np.searchsorted(self.codes, codes, side="left")
        hi = np.searchsorted(self.codes, codes, side="right")
        for q in np.nonzero(hi > lo)[0]:
            for j in range(lo[q], hi[q]):
                yield q, int(self.sid[j]), int(self.pos[j])


def _fit(x: np.ndarray, s: np.ndarray):
    A = np.column_stack([np.ones_like(s), s])
    (a, b), *_ = np.linalg.lstsq(A, x, rcond=None)
    return float(a), float(b), float(np.max(np.abs(x - (a + b * s))))


def scan_series(series: Series, index: StreamIndex, min_run: int | None = None) -> list[Match]:
    x = series.values
    m = index.window
    min_run = max(min_run or m, m)
    if len(x) < min_run:
        return []
    tol = tolerance_for(x)
    spread = float(np.max(x) - np.min(x))
    if spread == 0:
        return []

    windows = sliding_window_view(x, m)
    srt = np.sort(windows, axis=1)
    clean = np.min(np.diff(srt, axis=1), axis=1) > 2 * tol   # skip windows with near-ties
    starts = np.nonzero(clean)[0]
    if len(starts) == 0:
        return []
    w = windows[starts]

    found: dict[tuple, Match] = {}
    for sign, codes in ((1, _rank_codes(w)), (-1, _rank_codes(-w))):
        for q, sid, k in index.lookup(codes):
            i = int(starts[q])
            key = (sid, k - i)
            if key in found:
                continue
            s = index.streams[sid].values
            a, b, res = _fit(x[i:i + m], s[k:k + m])
            if res > tol or b == 0 or np.sign(b) != sign:
                continue
            # grow the run in both directions, refitting as it grows so the
            # offset and scale get more precise and the run is not cut short
            lo, hi = i, i + m
            while True:
                old = (lo, hi)
                while lo > 0 and k - (i - lo) - 1 >= 0 and \
                        abs(x[lo - 1] - (a + b * s[k - (i - lo) - 1])) <= tol:
                    lo -= 1
                while hi < len(x) and k + (hi - i) < len(s) and \
                        abs(x[hi] - (a + b * s[k + (hi - i)])) <= tol:
                    hi += 1
                k0 = k - (i - lo)
                a, b, res = _fit(x[lo:hi], s[k0:k0 + (hi - lo)])
                if (lo, hi) == old:
                    break
            n = hi - lo
            if n < min_run:
                continue
            p_each = min(1.0, 2 * tol / spread)
            trials = index.total_positions * len(x) * 2
            log10_chance = (n - 2) * math.log10(max(p_each, 1e-300)) + math.log10(trials)
            found[key] = Match(series.name, index.streams[sid].label, lo, k0, n, a, b,
                               series.locations[lo], series.locations[hi - 1], res, tol,
                               log10_chance)
    # keep the longest match per data region
    out = sorted(found.values(), key=lambda mt: -mt.length)
    kept: list[Match] = []
    for mt in out:
        if not any(mt.data_start >= k.data_start and
                   mt.data_start + mt.length <= k.data_start + k.length and
                   mt.stream == k.stream for k in kept):
            kept.append(mt)
    return sorted(kept, key=lambda mt: mt.data_start)
