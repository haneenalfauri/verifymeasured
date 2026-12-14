# Changelog

## 0.3.0
- New `--html` option for both commands: one self-contained report page with a summary,
  a card and a chart for every finding, value tables, and light and dark versions.
- The report opens with a conclusion: a plain-language verdict, findings ranked strongest
  first, and what to do next. Each card says what the finding means in plain words.
- Every finding now has a strength level (strong evidence, worth checking, weak signal),
  shown in the report and in the terminal output.
- New example `examples/demo_source_data.xlsx` with planted problems to try the report.

## 0.2.0
- New checks: duplicated runs (exact and shifted copies), last-digit test, impossible
  values (header-based rules and your own `--range` rules), and `--sd-groups`.
- New commands: `verifymeasured stats TABLE` (GRIM, GRIMMER, similar SDs) and
  `verifymeasured grim` for a single mean and SD.
- Findings are grouped by check, with strength of evidence and notes; `--report` writes
  them all to one CSV. `--checks` picks which checks to run.
- Fixed CSV separator detection for single-column files.

## 0.1.0
- First release: random number generator stream check.
