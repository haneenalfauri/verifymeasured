"""Command line.

    verifymeasured FILE [FILE ...]        check raw data files
    verifymeasured stats TABLE [TABLE ...] check reported means, SDs and sample sizes
    verifymeasured grim --mean 3.48 --n 25 [--sd 1.21] [--items 1]
"""

from __future__ import annotations

import argparse
import csv
import sys
import time

import numpy as np

from . import __version__
from .digits import find_digit_problems
from .duplicates import find_duplicates
from .findings import Finding, chance_text, level_from_chance
from .io import load_series
from .matcher import StreamIndex, scan_series
from .ranges import find_impossible, parse_rule
from .report import write_html
from .streams import BUILTIN, DEFAULT_SEEDS, builtin_streams, load_stream_dir
from .summary import check_table, grim, grimmer, sd_plot, sd_similarity_p

ALL_CHECKS = ["rng", "duplicates", "digits", "ranges"]
CHECK_NAMES = {
    "random-stream": "Values that match a random number generator",
    "duplicate-run": "Runs of values that appear twice",
    "last-digit": "Last digits that look typed or invented",
    "impossible-value": "Impossible values",
    "similar-SDs": "Group SDs that are too alike",
    "GRIM": "Impossible means (GRIM)",
    "GRIMMER": "Impossible SDs (GRIMMER)",
}


def _int_list(text: str) -> list[int]:
    out = []
    for part in text.split(","):
        part = part.strip()
        if "-" in part[1:]:
            lo, hi = part.split("-", 1)
            out += list(range(int(lo), int(hi) + 1))
        elif part:
            out.append(int(part))
    return out


def _print_findings(findings: list[Finding]) -> None:
    for check, title in CHECK_NAMES.items():
        group = [f for f in findings if f.check == check]
        if not group:
            continue
        print(f"=== {title} ({len(group)}) ===\n")
        for f in group:
            print(f.describe())
            print()


def _write_report(path: str, findings: list[Finding]) -> None:
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["check", "where", "summary", "details", "strength", "note"])
        for f in findings:
            w.writerow([f.check, f.where, f.summary, " | ".join(f.details), f.strength, f.note])


def _match_to_finding(m, series=None, index=None) -> Finding:
    sign = "+" if m.scale >= 0 else "-"
    return Finding(
        check="random-stream",
        where=m.series,
        summary=f"{m.length} values in a row equal {m.offset:.6g} {sign} {abs(m.scale):.6g} x "
                f"{m.stream}",
        details=[f"{m.first_location} to {m.last_location}; stream values "
                 f"{m.stream_start + 1} to {m.stream_start + m.length}",
                 f"largest misfit {m.max_residual:.2g} (rounding allows {m.tolerance:.2g})"],
        strength=chance_text(m.log10_chance),
        note="may be a placeholder or an unlabelled simulation; ask how the values were made",
        plot=_stream_plot(m, series, index),
        level=level_from_chance(m.log10_chance))


def _stream_plot(m, series, index, cap: int = 300):
    if series is None or index is None:
        return None
    stream = next((st for st in index.streams if st.label == m.stream), None)
    if stream is None:
        return None
    n = min(m.length, cap)
    x = series.values[m.data_start:m.data_start + n]
    s = stream.values[m.stream_start:m.stream_start + n]
    return {"type": "stream", "data": [float(v) for v in x],
            "fit": [float(m.offset + m.scale * v) for v in s],
            "locations": [str(v) for v in series.locations[m.data_start:m.data_start + n]],
            "stream": m.stream, "first_stream_value": m.stream_start + 1}


def _column_sd_groups(series) -> list[Finding]:
    by_source = {}
    for s in series:
        if s.kind == "column" and len(s.values) >= 3:
            by_source.setdefault(s.source, []).append(s)
    out = []
    for src, cols in by_source.items():
        if len(cols) < 3:
            continue
        sds = [float(np.std(c.values, ddof=1)) for c in cols]
        ns = [len(c.values) for c in cols]
        p = sd_similarity_p(sds, ns)
        if p < 0.01:
            out.append(Finding(
                "similar-SDs", src,
                f"the SDs of these {len(cols)} columns are more alike than real groups usually are",
                details=[", ".join(f"{c.name.split(' > ')[-1]} SD {sd:.4g} (n={n})"
                                   for c, sd, n in zip(cols, sds, ns))],
                strength=f"p = {p:.2g} (chance real data would give SDs this alike)",
                note="only meaningful if every column is a group measuring the same thing",
                level="moderate" if p < 0.001 else "weak",
                plot=sd_plot([c.name.split(" > ")[-1] for c in cols], sds, ns)))
    return out


# ------------------------------------------------------------------ commands

def scan_main(argv) -> int:
    p = argparse.ArgumentParser(
        prog="verifymeasured",
        description="Check data files for signs that values were not really measured. "
                    "Also: 'verifymeasured stats TABLE' and 'verifymeasured grim ...'.")
    p.add_argument("files", nargs="*", help=".xlsx .csv .tsv .txt .npy .npz .mat")
    p.add_argument("--checks", default=",".join(ALL_CHECKS),
                   help=f"comma list from {','.join(ALL_CHECKS)} (default: all)")
    g = p.add_argument_group("random number generator check")
    g.add_argument("--seeds", type=_int_list, default=None,
                   help="comma list and ranges, e.g. 0-100,1234 (default: common seeds)")
    g.add_argument("--add-seeds", type=_int_list, default=[], help="extra seeds")
    g.add_argument("--generators", default=None, help="see --list-generators")
    g.add_argument("--length", type=int, default=20000, help="values per stream (default 20000)")
    g.add_argument("--window", type=int, default=10, help="values per lookup window (default 10)")
    g.add_argument("--min-run", type=int, default=None, help="shortest run to report")
    g.add_argument("--streams-dir", action="append", default=[],
                   help="folder of streams from helpers/export_matlab_streams.m or export_r_streams.R")
    g.add_argument("--rows", action="store_true", help="also scan each row")
    g.add_argument("--list-generators", action="store_true")
    g = p.add_argument_group("other checks")
    g.add_argument("--min-dup", type=int, default=6,
                   help="shortest repeated run to look for (default 6)")
    g.add_argument("--digit-alpha", type=float, default=0.001,
                   help="significance level for the last-digit test (default 0.001)")
    g.add_argument("--range", action="append", default=[], metavar="PATTERN=MIN:MAX",
                   help="allowed range for columns whose header matches PATTERN, e.g. 'IOP=5:60'")
    g.add_argument("--no-default-ranges", action="store_true",
                   help="only use your own --range rules")
    g.add_argument("--sd-groups", action="store_true",
                   help="treat the columns of each sheet as groups and test whether their SDs "
                        "are too alike")
    p.add_argument("--report", help="write all findings to this CSV file")
    p.add_argument("--html", help="write a report page with charts to this .html file")
    p.add_argument("--version", action="version", version=f"verifymeasured {__version__}")
    args = p.parse_args(argv)

    if args.list_generators:
        print("\n".join(BUILTIN))
        return 0
    if not args.files:
        p.error("give at least one data file")
    checks = {c.strip() for c in args.checks.split(",") if c.strip()}
    unknown = checks - set(ALL_CHECKS)
    if unknown:
        p.error(f"unknown check(s): {', '.join(sorted(unknown))}")
    rules = [parse_rule(r) for r in args.range]

    t0 = time.time()
    index = None
    if "rng" in checks:
        seeds = (args.seeds if args.seeds is not None else DEFAULT_SEEDS) + args.add_seeds
        seeds = list(dict.fromkeys(seeds))
        gens = [x.strip() for x in args.generators.split(",")] if args.generators else None
        streams = builtin_streams(seeds, args.length, gens)
        for d in args.streams_dir:
            streams += load_stream_dir(d)
        index = StreamIndex(streams, window=args.window)
        print(f"Random-stream check: {len(streams)} streams "
              f"({len(seeds)} seeds, {args.length} values each).", file=sys.stderr)

    findings: list[Finding] = []
    n_series = 0
    for f in args.files:
        series = load_series(f, rows=args.rows)
        n_series += sum(1 for s in series if s.kind == "column")
        if index is not None:
            for s in series:
                findings += [_match_to_finding(m, s, index) for m in scan_series(s, index, args.min_run)]
        if "duplicates" in checks:
            findings += find_duplicates(series, min_len=args.min_dup)
        if "digits" in checks:
            findings += find_digit_problems(series, alpha=args.digit_alpha)
        if "ranges" in checks:
            findings += find_impossible(series, rules, use_defaults=not args.no_default_ranges)
        if args.sd_groups:
            findings += _column_sd_groups(series)

    _print_findings(findings)
    print(f"{len(findings)} finding(s) in {n_series} column(s) from {len(args.files)} file(s), "
          f"{time.time() - t0:.1f}s. Checks run: {', '.join(c for c in ALL_CHECKS if c in checks)}"
          + (", sd-groups" if args.sd_groups else "") + ".", file=sys.stderr)
    if not findings:
        print("Nothing flagged. This does not prove the data are real; it only means these "
              "checks found no problems.", file=sys.stderr)
    if args.report:
        _write_report(args.report, findings)
    if args.html:
        names = {"rng": "random-stream", "duplicates": "duplicate-run", "digits": "last-digit",
                 "ranges": "impossible-value"}
        run = [names[c] for c in ALL_CHECKS if c in checks] + (["similar-SDs"] if args.sd_groups else [])
        extra = (f"; random streams from {len(seeds)} seeds, {args.length} values each"
                 if "rng" in checks else "")
        write_html(args.html, findings, args.files, run, extra)
        print(f"Report written to {args.html}", file=sys.stderr)
    return 1 if findings else 0


def stats_main(argv) -> int:
    p = argparse.ArgumentParser(
        prog="verifymeasured stats",
        description="Check a table of reported statistics with GRIM, GRIMMER and the "
                    "SD-similarity test. Columns: mean, n, and optionally sd, items, label, group, "
                    "whole (yes for rows whose raw data are whole numbers). Save it as CSV so "
                    "trailing zeros (3.50) are kept.")
    p.add_argument("tables", nargs="+")
    p.add_argument("--sd-alpha", type=float, default=0.01,
                   help="flag SD sets with p below this (default 0.01)")
    p.add_argument("--whole-numbers", action="store_true",
                   help="treat every row as whole-number data (counts, Likert items), so GRIM and "
                        "GRIMMER run on all rows")
    p.add_argument("--report", help="write findings to this CSV file")
    p.add_argument("--html", help="write a report page with charts to this .html file")
    args = p.parse_args(argv)
    findings = []
    for t in args.tables:
        findings += check_table(t, sd_alpha=args.sd_alpha, whole_numbers=args.whole_numbers)
    _print_findings(findings)
    print(f"{len(findings)} finding(s) in {len(args.tables)} table(s).", file=sys.stderr)
    if not args.whole_numbers:
        print("GRIM and GRIMMER ran only on rows marked whole = yes. They are only valid when "
              "the raw data are whole numbers; use --whole-numbers if every row is.", file=sys.stderr)
    if args.report:
        _write_report(args.report, findings)
    if args.html:
        write_html(args.html, findings, args.tables, ["GRIM", "GRIMMER", "similar-SDs"],
                   "" if args.whole_numbers else "; GRIM and GRIMMER on rows marked whole = yes")
        print(f"Report written to {args.html}", file=sys.stderr)
    return 1 if findings else 0


def grim_main(argv) -> int:
    p = argparse.ArgumentParser(
        prog="verifymeasured grim",
        description="Check one reported mean (and SD) for whole-number data. "
                    "Type numbers exactly as printed, e.g. 3.50 not 3.5.")
    p.add_argument("--mean", required=True)
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--sd")
    p.add_argument("--items", type=int, default=1, help="number of items in a scale score")
    a = p.parse_args(argv)
    g = grim(a.mean, a.n, a.items)
    msg = {"consistent": "possible", "inconsistent": "IMPOSSIBLE",
           "not testable": "not testable (n too large for this many decimals)"}
    print(f"GRIM: mean {a.mean} with n = {a.n}" + (f", {a.items} items" if a.items > 1 else "")
          + f" is {msg[g.status]}")
    bad = g.status == "inconsistent"
    if a.sd is not None:
        if a.items != 1:
            print("GRIMMER: only works for single items (items = 1)")
        else:
            r = grimmer(a.mean, a.sd, a.n)
            print(f"GRIMMER: SD {a.sd} with that mean is {msg[r]}")
            bad = bad or r == "inconsistent"
    print("(Both tests assume the raw data are whole numbers, such as counts or Likert answers.)")
    return 1 if bad else 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "stats":
        return stats_main(argv[1:])
    if argv and argv[0] == "grim":
        return grim_main(argv[1:])
    return scan_main(argv)


if __name__ == "__main__":
    sys.exit(main())
