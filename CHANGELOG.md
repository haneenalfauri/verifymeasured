# Changelog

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
