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

    def describe(self) -> str:
        lines = [f"[{self.check}]  {self.where}", f"    {self.summary}"]
        lines += [f"    {d}" for d in self.details]
        if self.strength:
            lines.append(f"    strength: {self.strength}")
        if self.note:
            lines.append(f"    note: {self.note}")
        return "\n".join(lines)


def chance_text(log10_p: float) -> str:
    if log10_p < -1:
        return f"chance of a coincidence < 1 in 10^{int(-log10_p)}"
    return "chance of a coincidence is not negligible; check by hand"
