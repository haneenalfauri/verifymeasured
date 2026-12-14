"""Turn spreadsheets, CSV/TSV, text, .npy and .mat files into numeric series."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .matcher import Series


def _col_letter(j: int) -> str:
    s = ""
    j += 1
    while j:
        j, r = divmod(j - 1, 26)
        s = chr(65 + r) + s
    return s


def _table_series(df: pd.DataFrame, prefix: str, rows: bool, excel: bool) -> list[Series]:
    num = df.apply(pd.to_numeric, errors="coerce")
    out = []
    for j in range(num.shape[1]):
        col = num.iloc[:, j].to_numpy(dtype=float)
        ok = np.isfinite(col)
        if ok.sum() == 0:
            continue
        first = int(np.argmax(ok))
        title = ""
        for r in range(first - 1, -1, -1):  # nearest text cell above the numbers
            cell = df.iat[r, j]
            if isinstance(cell, str) and cell.strip():
                title = cell.strip()[:60]
                break
        idx = np.nonzero(ok)[0]
        name_col = _col_letter(j) if excel else str(j + 1)
        locs = [f"{_col_letter(j)}{r + 1}" if excel else f"row {r + 1}" for r in idx]
        label = f" ({title[:40]})" if title else ""
        out.append(Series(f"{prefix} > column {name_col}{label}", col[ok], locs,
                          title=title, source=prefix, kind="column"))
    if rows:
        for r in range(num.shape[0]):
            row = num.iloc[r, :].to_numpy(dtype=float)
            ok = np.isfinite(row)
            if ok.sum() < 4:
                continue
            idx = np.nonzero(ok)[0]
            locs = [f"{_col_letter(c)}{r + 1}" if excel else f"row {r + 1} col {c + 1}" for c in idx]
            out.append(Series(f"{prefix} > row {r + 1}", row[ok], locs,
                              source=prefix, kind="row"))
    return out


def _array_series(arr: np.ndarray, prefix: str, rows: bool) -> list[Series]:
    arr = np.asarray(arr)
    if not np.issubdtype(arr.dtype, np.number):
        return []
    arr = arr.astype(float)
    if arr.ndim == 0:
        return []
    if arr.ndim == 1 or 1 in arr.shape:
        flat = arr.ravel(order="F")
        ok = np.isfinite(flat)
        return [Series(prefix, flat[ok], [f"element {i + 1}" for i in np.nonzero(ok)[0]],
                       title=prefix.split(" > ")[-1], source=prefix, kind="column")]
    if arr.ndim > 2:
        flat = arr.ravel(order="F")  # MATLAB's column-major order
        ok = np.isfinite(flat)
        return [Series(f"{prefix} (all, column-major)", flat[ok],
                       [f"element {i + 1}" for i in np.nonzero(ok)[0]],
                       title=prefix.split(" > ")[-1], source=prefix, kind="column")]
    out = []
    for j in range(arr.shape[1]):
        c = arr[:, j]
        ok = np.isfinite(c)
        out.append(Series(f"{prefix} > column {j + 1}", c[ok],
                          [f"({i + 1},{j + 1})" for i in np.nonzero(ok)[0]],
                          title=prefix.split(" > ")[-1], source=prefix, kind="column"))
    if rows:
        for i in range(arr.shape[0]):
            r = arr[i, :]
            ok = np.isfinite(r)
            out.append(Series(f"{prefix} > row {i + 1}", r[ok],
                              [f"({i + 1},{j + 1})" for j in np.nonzero(ok)[0]],
                              source=prefix, kind="row"))
    flat = arr.ravel(order="F")
    ok = np.isfinite(flat)
    out.append(Series(f"{prefix} (all, column-major)", flat[ok],
                      [f"element {i + 1}" for i in np.nonzero(ok)[0]],
                      source=prefix, kind="flat"))
    return out


def sniff_delimiter(path, allow_space: bool = False) -> str:
    """Pick the separator among , ; tab | (and whitespace for .txt), never a letter."""
    import csv
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        sample = fh.read(65536)
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        if allow_space and any(" " in ln.strip() for ln in sample.splitlines()[:20]):
            return r"\s+"
        return ","


def load_series(path: str | Path, rows: bool = False) -> list[Series]:
    path = Path(path)
    ext = path.suffix.lower()
    name = path.name
    if ext in (".xlsx", ".xlsm", ".xls"):
        sheets = pd.read_excel(path, sheet_name=None, header=None)
        out = []
        for sheet, df in sheets.items():
            out += _table_series(df, f"{name} > {sheet}", rows, excel=True)
        return out
    if ext in (".csv", ".tsv", ".txt", ".dat"):
        sep = "\t" if ext == ".tsv" else sniff_delimiter(path, allow_space=ext in (".txt", ".dat"))
        df = pd.read_csv(path, header=None, sep=sep, engine="python", dtype=str,
                         skip_blank_lines=False)
        return _table_series(df, name, rows, excel=False)
    if ext == ".npy":
        return _array_series(np.load(path, allow_pickle=False), name, rows)
    if ext == ".npz":
        out = []
        with np.load(path, allow_pickle=False) as z:
            for k in z.files:
                out += _array_series(z[k], f"{name} > {k}", rows)
        return out
    if ext == ".mat":
        from scipy.io import loadmat
        try:
            d = loadmat(path)
        except NotImplementedError:
            raise SystemExit(f"{name}: MATLAB v7.3 files are not supported; "
                             "re-save with save(..., '-v7') or export to CSV.")
        out = []
        for k, v in d.items():
            if not k.startswith("__"):
                out += _array_series(v, f"{name} > {k}", rows)
        return out
    raise SystemExit(f"{name}: unsupported file type {ext!r}")
