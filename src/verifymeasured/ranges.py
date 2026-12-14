"""Impossible values: numbers outside the range their column can take.

Default rules are chosen from the column header (for example a header containing
"%" must stay between 0 and 100). Add your own with --range "PATTERN=MIN:MAX",
where PATTERN is matched (ignoring case) against the header or the column name,
such as --range "column F=0:360" or --range "IOP=5:60".
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .findings import Finding
from .matcher import Series


@dataclass
class Rule:
    label: str
    pattern: re.Pattern
    lo: float = -math.inf
    hi: float = math.inf
    exclude: re.Pattern | None = None

    def applies(self, title: str) -> bool:
        return bool(self.pattern.search(title)) and not (self.exclude and self.exclude.search(title))

    def text(self) -> str:
        lo = "" if self.lo == -math.inf else f"{self.lo:g}"
        hi = "" if self.hi == math.inf else f"{self.hi:g}"
        if lo and hi:
            return f"{lo} to {hi}"
        return f"at least {lo}" if lo else f"at most {hi}"


def _w(words: str) -> re.Pattern:
    """Match any of the words as a whole word (letters on either side break the match)."""
    return re.compile(r"(?<![a-z])(" + words + r")(?![a-z])", re.I)


# headers describing changes, differences or transformed values can be negative or above 100
CHANGE = re.compile(r"change|chg|delta|\u0394|diff|difference|increase|decrease|growth|"
                    r"relative to|vs\.? baseline|log|z-score|zscore|residual|error|bias|shift|"
                    r"slope|normali[sz]ed|centered|centred|corrected", re.I)

DEFAULT_RULES = [
    Rule("percentage", re.compile(r"%|(?<![a-z])(percent|percentage|pct)(?![a-z])", re.I), 0, 100, CHANGE),
    Rule("age (years)", _w(r"age|age_years|age \(y\w*\)"), 0, 120),
    Rule("probability or p-value", _w(r"probability|p-value|p value|p_value|pval|p-val"), 0, 1),
    Rule("proportion", _w(r"proportion"), 0, 1),
    Rule("correlation", _w(r"correlation|pearson r|spearman rho"), -1, 1),
    Rule("non-negative quantity",
         _w(r"concentration|conc|counts?|mass|weight|volume|duration|diameter|area|"
            r"length|distance|height|bmi|variance|std|sd|sem|standard deviation"), 0, math.inf,
         CHANGE),
]


def parse_rule(text: str) -> Rule:
    """'PATTERN=MIN:MAX', either bound may be empty."""
    if "=" not in text or ":" not in text.split("=", 1)[1]:
        raise ValueError(f"range rule {text!r} should look like 'PATTERN=MIN:MAX'")
    pat, bounds = text.rsplit("=", 1)
    lo, hi = bounds.split(":", 1)
    return Rule(f"your rule '{pat}'", re.compile(re.escape(pat.strip()), re.I),
                float(lo) if lo.strip() else -math.inf,
                float(hi) if hi.strip() else math.inf)


def find_impossible(series: list[Series], user_rules: list[Rule] | None = None,
                    use_defaults: bool = True) -> list[Finding]:
    out = []
    for s in series:
        if s.kind != "column":
            continue
        rules = [r for r in (user_rules or []) if r.pattern.search(s.title) or r.pattern.search(s.name)]
        if not rules and use_defaults and s.title:
            rules = [r for r in DEFAULT_RULES if r.applies(s.title)][:1]
        for r in rules:
            bad = [(i, v) for i, v in enumerate(s.values) if v < r.lo or v > r.hi]
            if not bad:
                continue
            shown = ", ".join(f"{v:g} at {s.locations[i]}" for i, v in bad[:5])
            more = f" (and {len(bad) - 5} more)" if len(bad) > 5 else ""
            out.append(Finding(
                check="impossible-value",
                where=s.name,
                summary=f"{len(bad)} value(s) outside {r.text()} for a {r.label}",
                details=[shown + more],
                note="" if r.label.startswith("your rule") else
                "rule chosen from the column header; ignore if the header means something else",
                plot={"type": "range", "values": [float(v) for v in s.values[:2000]],
                      "locations": [str(x) for x in s.locations[:2000]],
                      "lo": None if r.lo == -math.inf else r.lo,
                      "hi": None if r.hi == math.inf else r.hi}))
    return out
