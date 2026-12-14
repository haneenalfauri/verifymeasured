"""A common shape for everything the checks report."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Finding:
    check: str                 # "random-stream", "duplicate-run", "last-digit", ...
    where: str                 # series or table row the finding is about
    summary: str               # one line saying what was found
    details: list[str] = field(default_factory=list)
    strength: str = ""         # e.g. "chance < 1 in 10^40" or "p = 2e-05"
    note: str = ""             # innocent explanations worth checking first
    plot: dict | None = None   # data for the chart in the HTML report
    level: str = "moderate"    # "strong", "moderate" or "weak": how much the finding weighs

    def describe(self) -> str:
        tag = {"strong": "STRONG EVIDENCE", "moderate": "WORTH CHECKING", "weak": "WEAK SIGNAL"}[self.level]
        lines = [f"[{self.check}] [{tag}]  {self.where}", f"    {self.summary}"]
        lines += [f"    {d}" for d in self.details]
        if self.strength:
            lines.append(f"    strength: {self.strength}")
        if self.note:
            lines.append(f"    note: {self.note}")
        return "\n".join(lines)


def level_from_chance(log10_p: float) -> str:
    """Strong below 1 in 10^10, worth checking below 1 in 1000, otherwise weak."""
    return "strong" if log10_p < -10 else "moderate" if log10_p < -3 else "weak"


def chance_text(log10_p: float) -> str:
    if log10_p < -1:
        return f"chance of a coincidence < 1 in 10^{int(-log10_p)}"
    return "chance of a coincidence is not negligible; check by hand"
