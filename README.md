# verifymeasured

[![PyPI](https://img.shields.io/pypi/v/verifymeasured)](https://pypi.org/project/verifymeasured/)

Check research data for signs that values were not really measured, before they end
up in a figure, a paper or a data deposit. Use it on your own data before you submit,
or on public source data when you review a paper.

| Check | What it finds |
|---|---|
| Random streams | values that equal the output of a random number generator with a common seed, e.g. `np.random.seed(42); np.random.randn(...)` |
| Duplicated runs | a run of values that appears twice, copied exactly or copied and shifted by a constant |
| Last digits | final digits that are far too uneven (typed or invented numbers) or suspiciously even |
| Impossible values | percentages above 100, negative ages or concentrations, p-values above 1, and your own limits |
| GRIM / GRIMMER | reported means and SDs that no whole-number data set of that size could produce |
| Similar SDs | groups whose SDs are much more alike than real samples would be |

The random-stream check was inspired by Blacklight's December 2026 report *"Hundreds of
papers report randomly generated numbers as data"*. This is an independent
implementation of that idea, together with standard checks used by research-integrity
investigators.

## Install

```bash
pip install verifymeasured
```

To install the latest version from GitHub instead:
`pip install git+https://github.com/haneenalfauri/verifymeasured`

## Check raw data files

```bash
verifymeasured mydata.xlsx                      # .xlsx .xls .csv .tsv .txt .npy .npz .mat (v7)
verifymeasured figures/*.csv --report findings.csv
verifymeasured mydata.xlsx --checks rng,duplicates   # run only some checks
```

Add `--html report.html` to any command to get a report page with charts (see
[HTML report](#html-report) below).

Every numeric column of every sheet is checked. Findings are grouped by check and
labelled STRONG EVIDENCE, WORTH CHECKING or WEAK SIGNAL, each with where it is, how
strong the evidence is, and innocent explanations worth ruling out first. The exit code is 1 if anything was found and 0 otherwise, so it can run as a
pre-submission check or in CI.

Example (the PLOS One case from the report, in `examples/`):

```
=== Values that match a random number generator (1) ===

[random-stream]  vo2_plos_one_example.csv > column 2 (VO2_L_per_min)
    15 values in a row equal 3.58 + 0.25 x numpy-legacy randn (seed 42)
    row 2 to row 16; stream values 1 to 15
```

### Random streams

Regenerates what common generators produce from common seeds and looks for runs of 10
or more of your values that fit `a + b * stream` to within rounding, for any offset `a`
and scale `b`. Built in: NumPy (`np.random.seed` and `default_rng`, normal and uniform),
Python's `random`, MATLAB's `rand`, and PyTorch if installed, each for 38 common seeds
and the first 20,000 values.

Options: `--seeds 0-1000`, `--add-seeds 7777`, `--length 100000`, `--generators ...`
(`--list-generators`), `--rows`.

MATLAB's `randn` and R can't be recreated outside those programs. Export their streams
once and pass the folder:

```matlab
export_matlab_streams('matlab_streams')    % helpers/export_matlab_streams.m
```
```bash
Rscript helpers/export_r_streams.R r_streams
verifymeasured data.xlsx --streams-dir matlab_streams --streams-dir r_streams
```

### Duplicated runs

Looks for 6 or more values in a row (`--min-dup`) that appear twice in the same file,
within a column or across columns and sheets, either exactly or with every value shifted
by the same amount. Each run gets a rough chance of a coincidence based on how common
its values are in that column, so repeats of common values (scores on a 1-7 scale, small
counts) are not reported, and neither are evenly spaced runs such as time points. A whole
column repeated in two sheets is reported with a note, because source data often shows
the same data in two panels.

### Last digits

When measurements are recorded more precisely than their natural spread, the last digit
is essentially random, so 0-9 each turn up about 10% of the time. Hand-typed or invented
numbers usually favour some digits (often 0 and 5). The test needs at least 50 values and
a spread of at least 20 steps of the last digit; it skips columns that go up in equal
steps (time axes, IDs), works in units of the recording step when every value is a
multiple of it, and corrects for the number of columns tested (`--digit-alpha`, default
0.001).

### Impossible values

Rules are chosen from column headers: `%`/percent 0-100, age 0-120, probability or
p-value 0-1, proportion 0-1, correlation -1 to 1, and non-negative quantities
(concentration, count, mass, weight, volume, duration, length, area, SD, ...). Headers
that describe a change or difference ("% change", "weight difference", "log ...") are
left alone. Add your own rules, matched against the header or the column name:

```bash
verifymeasured data.xlsx --range "IOP=5:60" --range "column F=0:360" --range "RT (ms)=100:"
```

Use `--no-default-ranges` to apply only your own rules.

### Similar SDs in raw data

`--sd-groups` treats the columns of each sheet as groups of the same measurement and
tests whether their SDs are too alike (see below). It is off by default because it only
makes sense when every column measures the same thing.

## Check reported statistics (tables in a paper)

Put the reported numbers in a CSV, typed exactly as printed (`3.50`, not `3.5`):

```
label,mean,sd,n,items,group,whole
Control anxiety,3.48,1.23,25,1,Table 2,yes
Drug anxiety,3.47,1.10,25,1,Table 2,yes
Baseline IOP,16.2,3.10,40,,Table 1,
```

```bash
verifymeasured stats table.csv
verifymeasured grim --mean 3.48 --n 25 --sd 1.23     # one quick check
```

- **GRIM** (Brown & Heathers, 2016): for whole-number data, a mean of n values must be a
  whole-number total divided by n (times the number of items for scale scores). With
  n = 25, 3.48 is possible (87/25) but 3.47 is not.
- **GRIMMER** (Anaya, 2016): the same idea for the SD, using the fact that the sum of
  squares is a whole number with the same parity as the total. Single items only.
- **Similar SDs** (Simonsohn, 2013): compares the spread of the reported SDs in each
  `group` with simulated spreads for real samples of the same sizes. Needs at least 3
  rows per group.

GRIM and GRIMMER are only valid when the raw data are whole numbers (counts, Likert
answers), so they run only on rows with `whole` = yes, or on every row with
`--whole-numbers`.

## HTML report

```bash
verifymeasured mydata.xlsx --html report.html
verifymeasured stats table.csv --html table_report.html
```

One self-contained page you can open in any browser, attach to an email or print. It
needs no internet and loads no scripts, so your data never leaves your computer. It has:

- a **conclusion** at the top: a plain-language verdict, every finding ranked from
  strongest to weakest, and what to do next
- a strength label on every finding: **Strong evidence** (a pattern real measurements
  practically never produce), **Worth checking** (an error or unlikely pattern that also
  has innocent explanations) or **Weak signal** (a pattern real data sometimes shows too)
- a count of findings for each check
- one card per finding: where it is, what it means in plain words, how strong the
  evidence is, and what to check first
- a chart for each finding: your values over the matching generator output, both copies
  of a repeated run, the count of each last digit against an even split, values against
  their allowed range, and reported SDs against the range real samples would fall in
- a "Show values" table under every chart, and hover labels on each point
- light and dark versions that follow your system setting

**[See an example report](https://haneenalfauri.github.io/verifymeasured/)**, made from the
demo file, which has one planted problem for four of the checks. To make it yourself:

```bash
verifymeasured examples/demo_source_data.xlsx --html demo_report.html
```

## Limits

- **Nothing flagged does not prove data are real.** Each check only rules out the kind of
  problem it looks for.
- **A finding is not proof of misconduct.** Placeholders, unlabelled simulations, data
  shown twice on purpose, rounding conventions and typos all trigger checks. Read the
  notes, and ask the authors before drawing conclusions about anyone else's work.
- The random-stream check misses unusual seeds or software, sorted or shuffled values,
  integer draws (`randint`) and non-linear transforms.
- The coincidence chances and p-values are rough guides, not exact probabilities.

## Tests

```bash
pip install -e ".[test]" && pytest
```

## Author

Created by Haneen Alfauri ([ORCID 0000-0002-7451-8633](https://orcid.org/0000-0002-7451-8633)), Washington University in St. Louis.
If you use verifymeasured in your work, please cite it (see "Cite this repository" on GitHub).
