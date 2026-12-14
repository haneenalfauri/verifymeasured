# verifymeasured

Check your data files for numbers that were actually produced by a random number
generator with a common seed, for example `np.random.seed(42); np.random.randn(...)`,
before they end up in a figure, a paper or a data deposit.

Inspired by Blacklight's December 2026 report *"Hundreds of papers report randomly
generated numbers as data"*, which found published "measured" data that matched
RNG streams exactly. This is an independent implementation of the general idea.

## Why this works

A seeded generator always produces the same list of numbers. Placeholder or fake
data is usually `mean + scale * stream`, maybe rounded. verifymeasured regenerates the
streams for common generators and seeds and looks for any run of your values that
fits `a + b * stream` to within rounding. Any offset `a` and scale `b` (including
negative) are allowed, so `np.random.normal(3.58, 0.25, 15)` is caught as well as
`3.58 + 0.25 * np.random.randn(15)`.

A single matching number means nothing. A run of 10 or more in the same order is
another matter: each extra value that matches to rounding precision multiplies the
odds of a coincidence down, and verifymeasured reports a rough, conservative estimate
that already accounts for how many places it searched.

## Install and run

```bash
pip install verifymeasured           # from this folder
verifymeasured mydata.xlsx       # .xlsx .xls .csv .tsv .txt .npy .npz .mat (v7)
verifymeasured figures/*.csv --rows --report matches.csv
```

Exit code is 1 if anything matched and 0 otherwise, so it can run as a pre-submission
check or in CI. Every numeric column is scanned (and every row with `--rows`); for
`.mat` and `.npy` arrays the column-major flattened array is scanned too.

Example output for the PLOS One case from the report (`examples/`):

```
MATCH  vo2_plos_one_example.csv > column 2 (VO2_L_per_min)
       row 2 to row 16 (15 values in a row)
       = 3.58 + 0.25 x numpy-legacy randn (seed 42), stream values 1 to 15
```

## What is checked

Built in (pure Python, reproduced exactly), each for 38 common seeds
(0-13, 21, 42, 69, 100, 123, 1234, 1337, 2020-2026, 12345 and others) and the first
20,000 values:

| Generator | Covers |
|---|---|
| numpy-legacy randn | `np.random.seed(s)` then `randn`, `normal`, `standard_normal` |
| numpy-legacy rand | `np.random.seed(s)` then `rand`, `random`, `uniform` |
| numpy-Generator normal / random | `np.random.default_rng(s).normal / .random / .uniform` |
| python random.gauss / normalvariate / random | `random.seed(s)` |
| matlab rand (twister) | `rng(s); rand` (same Mersenne Twister as NumPy; `rng(0)` = seed 5489) |
| torch randn / rand | `torch.manual_seed(s)`, only if PyTorch is installed |

Change the search with `--seeds 0-1000`, `--add-seeds 7777`, `--length 100000`,
`--generators "numpy-legacy randn,matlab rand (twister)"` (`--list-generators`).

### MATLAB `randn` and R

MATLAB's `randn` and R's `rnorm`/`runif` can't be recreated outside those programs.
Export their streams once and pass the folder:

```matlab
export_matlab_streams('matlab_streams')    % helpers/export_matlab_streams.m
```
```bash
Rscript helpers/export_r_streams.R r_streams
verifymeasured data.xlsx --streams-dir matlab_streams --streams-dir r_streams
```

`examples/hoijman_nature_2021_fig2h_angles.csv` holds the 78 angles from the report's
MATLAB example (`round(30 * z(1159:1236), 4)` after `z = randn(1236, 1)`). It only
matches once MATLAB streams are supplied.

## Limits

- **No match does not prove data are real.** It only rules out the generators, seeds
  and stream lengths checked. Unusual seeds, other software, sorted or shuffled
  values, integer draws (`randint`) and non-linear transforms are not detected.
- Values that were heavily rounded (one or two significant digits) give weak evidence
  and may be missed.
- A match does not say anything about intent: it may be a placeholder that was never
  replaced, or a simulation that was not labelled as one. Label simulated data, and
  check matches by hand before drawing conclusions about anyone else's work.

## Tests

```bash
pip install -e ".[test]" && pytest
```

## Author

Created by Haneen Alfauri ([ORCID 0000-0002-7451-8633](https://orcid.org/0000-0002-7451-8633)), Washington University in St. Louis.
If you use verifymeasured in your work, please cite it (see "Cite this repository" on GitHub).
