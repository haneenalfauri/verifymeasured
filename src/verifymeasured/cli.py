"""Command line: verifymeasured FILE [FILE ...]"""

from __future__ import annotations

import argparse
import csv
import sys
import time

from . import __version__
from .io import load_series
from .matcher import StreamIndex, scan_series
from .streams import BUILTIN, DEFAULT_SEEDS, builtin_streams, load_stream_dir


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


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="verifymeasured",
        description="Check data files for numbers that come from a known random number "
                    "generator and seed (for example np.random.seed(42); randn).")
    p.add_argument("files", nargs="*", help=".xlsx .csv .tsv .txt .npy .npz .mat")
    p.add_argument("--seeds", type=_int_list, default=None,
                   help="comma list and ranges, e.g. 0-100,1234,2024 (default: common seeds)")
    p.add_argument("--add-seeds", type=_int_list, default=[],
                   help="extra seeds on top of the default list")
    p.add_argument("--generators", default=None,
                   help="comma list of generator names (see --list-generators)")
    p.add_argument("--length", type=int, default=20000,
                   help="how many values of each stream to check (default 20000)")
    p.add_argument("--window", type=int, default=10,
                   help="values per lookup window (default 10)")
    p.add_argument("--min-run", type=int, default=None,
                   help="shortest run to report (default = window)")
    p.add_argument("--streams-dir", action="append", default=[],
                   help="folder of extra streams from helpers/export_matlab_streams.m "
                        "or helpers/export_r_streams.R")
    p.add_argument("--rows", action="store_true", help="also scan each row, not only columns")
    p.add_argument("--report", help="write matches to this CSV file")
    p.add_argument("--list-generators", action="store_true")
    p.add_argument("--version", action="version", version=f"verifymeasured {__version__}")
    args = p.parse_args(argv)

    if args.list_generators:
        print("\n".join(BUILTIN))
        return 0
    if not args.files:
        p.error("give at least one data file")

    seeds = (args.seeds if args.seeds is not None else DEFAULT_SEEDS) + args.add_seeds
    seeds = list(dict.fromkeys(seeds))
    gens = [g.strip() for g in args.generators.split(",")] if args.generators else None

    t0 = time.time()
    streams = builtin_streams(seeds, args.length, gens)
    for d in args.streams_dir:
        streams += load_stream_dir(d)
    index = StreamIndex(streams, window=args.window)
    print(f"Checking against {len(streams)} streams "
          f"({len(seeds)} seeds, {args.length} values each)...", file=sys.stderr)

    matches, n_series = [], 0
    for f in args.files:
        for s in load_series(f, rows=args.rows):
            n_series += 1
            matches += scan_series(s, index, args.min_run)

    for m in matches:
        print(m.describe())
        print()
    print(f"{len(matches)} match(es) in {n_series} series from {len(args.files)} file(s), "
          f"{time.time() - t0:.1f}s.", file=sys.stderr)
    if not matches:
        print("No runs matched any known generator stream. This does not prove the data "
              "are real; it only rules out the generators and seeds checked.", file=sys.stderr)

    if args.report:
        with open(args.report, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["series", "first", "last", "length", "stream", "stream_first",
                        "stream_last", "offset", "scale", "max_residual", "tolerance",
                        "log10_chance"])
            for m in matches:
                w.writerow([m.series, m.first_location, m.last_location, m.length, m.stream,
                            m.stream_start + 1, m.stream_start + m.length, m.offset, m.scale,
                            m.max_residual, m.tolerance, round(m.log10_chance, 1)])
    return 1 if matches else 0


if __name__ == "__main__":
    sys.exit(main())
