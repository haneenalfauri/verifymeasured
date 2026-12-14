"""Write findings as one self-contained HTML page.

No internet, scripts or fonts are needed to open it: charts are inline SVG, and
every chart has a 'Show values' table underneath. The page follows the viewer's
light or dark setting. All text that comes from data files is escaped.
"""

from __future__ import annotations

import datetime as _dt
import math
from html import escape

from . import __version__
from .findings import Finding

CHECK_TITLES = {
    "random-stream": ("Random streams", "Values that equal the output of a random number generator"),
    "duplicate-run": ("Duplicated runs", "Runs of values that appear twice"),
    "last-digit": ("Last digits", "Last digits that look typed or invented"),
    "impossible-value": ("Impossible values", "Values outside the range their column can take"),
    "GRIM": ("GRIM", "Means that whole-number data of that size cannot produce"),
    "GRIMMER": ("GRIMMER", "SDs that whole-number data with that mean cannot produce"),
    "similar-SDs": ("Similar SDs", "Group SDs that are more alike than real samples would be"),
}

LEVELS = {
    "strong": ("Strong evidence", "!"),
    "moderate": ("Worth checking", "?"),
    "weak": ("Weak signal", "i"),
}
LEVEL_ORDER = {"strong": 0, "moderate": 1, "weak": 2}

MEANING = {
    "random-stream": "These numbers are exactly what a random number generator produces from a "
                     "common starting seed. Real measurements cannot match a generator's output value "
                     "for value, so these values almost certainly came from the generator, not from measurements.",
    "duplicate-run": "The same sequence of values appears in two places. Independent measurements "
                     "practically never repeat exactly, so one block was most likely copied from the other.",
    "last-digit": "In real measurements the last digit is close to random. Here some digits turn up "
                  "far more often than others, which is typical of numbers that were rounded, estimated "
                  "or typed in by hand.",
    "last-digit-even": "The last digits are spread more evenly than chance usually allows. Real data "
                       "has some natural unevenness, so this can be a sign of constructed numbers, "
                       "but it is weak on its own.",
    "impossible-value": "These values fall outside what this quantity can take, so they are errors of "
                        "some kind: a typo, a wrong unit, a mislabelled column, or invented data.",
    "GRIM": "No set of whole numbers of this size averages to this mean, so the mean, the sample "
            "size or the rounding is wrong as reported.",
    "GRIMMER": "The mean is possible, but no set of whole numbers with this mean and sample size has "
               "this SD, so one of the three numbers is wrong as reported.",
    "similar-SDs": "Separate groups vary by chance, so their SDs usually differ more than this. SDs "
                   "this alike are rare in real data.",
}

NEXT = {
    "random-stream": "Find where the generated values came from: search the analysis code for random "
                     "seeds (np.random.seed, default_rng, randn, rng in MATLAB) and compare the values "
                     "with the raw instrument or lab files.",
    "duplicate-run": "Compare both copies with the raw files to see which one is real, and check whether "
                     "the same data was meant to appear in two places.",
    "last-digit": "Check how these values were recorded (by hand, rounded, read off a scale) and compare "
                  "a sample of them with the original records.",
    "impossible-value": "Look up the impossible entries in the original records and correct typos, "
                        "units or column labels.",
    "GRIM": "Confirm the sample size actually analysed (dropouts, missing values) and how the mean was rounded.",
    "GRIMMER": "Confirm the sample size, and whether the reported SD is really an SD and not a standard error.",
    "similar-SDs": "Recompute the SDs from the raw data for these groups.",
}


def _icon(level: str) -> str:
    glyph = LEVELS[level][1]
    return (f'<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="8" fill="var(--lv)"/>'
            f'<text x="8" y="12" text-anchor="middle" font-size="11" font-weight="700" '
            f'style="fill:#fff">{glyph}</text></svg>')


def _badge(level: str) -> str:
    return f'<span class="badge lv-{level}">{_icon(level)}{LEVELS[level][0]}</span>'


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _meaning(f: Finding) -> str:
    if f.check == "last-digit" and "more even" in f.summary:
        return MEANING["last-digit-even"]
    return MEANING.get(f.check, "")


CSS = """
.vm { color-scheme: light;
  --surface: #ffffff; --surface-2: #f6f6f4; --border: #e2e2de;
  --text: #191919; --text-2: #666666; --grid: #ececea; --axis: #b8b8b4;
  --s1: #257de0; --s2: #f47230; --band: rgba(37,125,224,0.13); --muted: #a9a9a4;
  --critical: #dc3c3d; --warning: #fbb315; --good: #0aac23; --serious: #f18a59;
  --page: #f4f4f1; }
@media (prefers-color-scheme: dark) { :root:where(:not([data-theme="light"])) .vm {
  color-scheme: dark; --surface: #191919; --surface-2: #222220; --border: #34342f;
  --text: #efefef; --text-2: #9c9c9c; --grid: #2b2b28; --axis: #55554f;
  --s1: #338ced; --s2: #e76624; --band: rgba(51,140,237,0.20); --muted: #6c6c66;
  --page: #121211; } }
:root[data-theme="dark"] .vm { color-scheme: dark; --surface: #191919; --surface-2: #222220;
  --border: #34342f; --text: #efefef; --text-2: #9c9c9c; --grid: #2b2b28; --axis: #55554f;
  --s1: #338ced; --s2: #e76624; --band: rgba(51,140,237,0.20); --muted: #6c6c66;
  --page: #121211; }
* { box-sizing: border-box; }
body { margin: 0; }
.vm { background: var(--page); color: var(--text); min-height: 100vh;
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
.wrap { max-width: 920px; margin: 0 auto; padding: 32px 20px 64px; }
h1 { font-size: 26px; margin: 0 0 4px; letter-spacing: -0.01em; }
h2 { font-size: 19px; margin: 40px 0 2px; }
.sub { color: var(--text-2); margin: 0; }
.meta { color: var(--text-2); font-size: 13px; margin-top: 10px; }
.meta code { font-size: 12px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 10px; margin: 24px 0 8px; }
.tile { background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  padding: 12px 14px; text-decoration: none; color: inherit; display: block; }
.tile .num { font-size: 28px; font-weight: 650; line-height: 1.1; }
.tile .lab { color: var(--text-2); font-size: 13px; }
.tile.zero .num { color: var(--text-2); font-weight: 500; }
.ok { border: 1px solid var(--border); border-left: 4px solid var(--good); border-radius: 10px;
  padding: 14px 16px; background: var(--surface-2); margin-top: 16px; }
.card { border: 1px solid var(--border); border-radius: 12px; padding: 16px 18px;
  margin: 14px 0; background: var(--surface); scroll-margin-top: 16px; }
.where { font-size: 13px; color: var(--text-2); word-break: break-word; }
.summary { font-weight: 600; margin: 4px 0 6px; }
.details { margin: 0 0 8px; padding-left: 18px; color: var(--text); font-size: 14px; }
.details li { word-break: break-word; }
.row { display: flex; gap: 8px; flex-wrap: wrap; margin: 6px 0; font-size: 13px; }
.pill { border-radius: 999px; padding: 2px 10px; background: var(--surface-2);
  border: 1px solid var(--border); }
.note { font-size: 13px; color: var(--text-2); margin: 6px 0 0; }
.note b { color: var(--text); font-weight: 600; }
svg { display: block; width: 100%; height: auto; margin-top: 10px; }
svg text { fill: var(--text-2); font-size: 11px; font-family: inherit; }
svg .lbl { fill: var(--text); font-size: 12px; }
.legend { display: flex; gap: 16px; flex-wrap: wrap; font-size: 12px; color: var(--text-2);
  margin-top: 8px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.key-line { width: 16px; height: 0; border-top: 2px solid; display: inline-block; }
.key-dash { width: 16px; height: 0; border-top: 2px dashed; display: inline-block; }
.key-dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
.key-band { width: 16px; height: 10px; display: inline-block; background: var(--band); }
details.vals { margin-top: 8px; font-size: 13px; }
details.vals summary { cursor: pointer; color: var(--text-2); }
details.vals table { border-collapse: collapse; margin-top: 6px; font-variant-numeric: tabular-nums; }
details.vals td, details.vals th { border-bottom: 1px solid var(--border); padding: 2px 10px 2px 0;
  text-align: left; }
.panel-title { font-size: 13px; color: var(--text-2); margin-top: 12px; word-break: break-word; }
footer { margin-top: 48px; border-top: 1px solid var(--border); padding-top: 16px;
  color: var(--text-2); font-size: 13px; }
footer ul { padding-left: 18px; }
svg .hit:hover { stroke: var(--text); stroke-width: 1.5px; }
.lv-strong { --lv: var(--critical); } .lv-moderate { --lv: var(--serious); }
.lv-weak { --lv: var(--warning); } .lv-none { --lv: var(--good); }
.card { border-left: 4px solid var(--lv, var(--border)); }
.badge { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 600;
  border: 1px solid var(--lv); border-radius: 999px; padding: 2px 10px 2px 6px; white-space: nowrap; }
.badge svg { width: 14px; height: 14px; margin: 0; display: inline; }
.card-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; }
.meaning { margin: 8px 0; font-size: 14px; }
.meaning b { font-weight: 600; }
.verdict { background: var(--surface); border: 1px solid var(--border); border-left: 6px solid var(--lv);
  border-radius: 14px; padding: 20px 22px; margin: 24px 0 8px; }
.verdict .eyebrow { font-size: 12px; text-transform: uppercase; letter-spacing: 0.08em;
  color: var(--text-2); font-weight: 600; }
.verdict .headline { font-size: 21px; font-weight: 650; margin: 4px 0 6px; line-height: 1.3; }
.verdict p { margin: 0 0 10px; }
.counts { display: flex; gap: 8px; flex-wrap: wrap; margin: 12px 0 4px; }
.verdict h3 { font-size: 14px; margin: 18px 0 6px; }
.top { list-style: none; padding: 0; margin: 0; }
.top li { display: flex; gap: 10px; align-items: baseline; padding: 7px 0;
  border-top: 1px solid var(--border); font-size: 14px; }
.top li:first-child { border-top: 0; }
.top .badge { min-width: 142px; flex: none; }
.top a { color: var(--text); text-decoration: none; }
.top a:hover { text-decoration: underline; }
.top .w { color: var(--text-2); font-size: 12px; display: block; word-break: break-word; }
.next { margin: 0; padding-left: 18px; font-size: 14px; }
.next li { margin: 4px 0; }
.bycheck { font-size: 13px; color: var(--text-2); margin: 28px 0 0; font-weight: 600;
  text-transform: uppercase; letter-spacing: 0.08em; }
@media print { .card { break-inside: avoid; } details.vals { display: none; } }
"""

W, ML, MR, MT, MB = 640, 56, 16, 10, 28


def _fmt(v: float) -> str:
    if v == 0:
        return "0"
    a = abs(v)
    if a >= 1e5 or a < 1e-3:
        return f"{v:.3g}"
    return f"{v:.6g}"


def _ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    if not math.isfinite(lo) or not math.isfinite(hi):
        return []
    if hi == lo:
        return [lo]
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), default=raw)
    start = math.ceil(lo / step) * step
    out, t = [], start
    while t <= hi + step * 1e-9:
        out.append(round(t, 12))
        t += step
    return out


class _Plot:
    def __init__(self, ylo, yhi, n, h=200, pad=0.06):
        if yhi == ylo:
            ylo, yhi = ylo - 1, yhi + 1
        span = yhi - ylo
        self.ylo, self.yhi = ylo - span * pad, yhi + span * pad
        self.n, self.h = n, h
        self.parts: list[str] = []

    def x(self, i):
        inner = W - ML - MR
        return ML + (inner / 2 if self.n <= 1 else inner * i / (self.n - 1))

    def y(self, v):
        return MT + (self.h - MT - MB) * (1 - (v - self.ylo) / (self.yhi - self.ylo))

    def grid(self):
        for t in _ticks(self.ylo, self.yhi):
            yy = self.y(t)
            self.parts.append(f'<line x1="{ML}" x2="{W - MR}" y1="{yy:.1f}" y2="{yy:.1f}" '
                              f'stroke="var(--grid)"/>'
                              f'<text x="{ML - 8}" y="{yy + 4:.1f}" text-anchor="end">{_fmt(t)}</text>')
        self.parts.append(f'<line x1="{ML}" x2="{W - MR}" y1="{self.h - MB}" y2="{self.h - MB}" '
                          f'stroke="var(--axis)"/>')

    def xlabels(self, labels: list[str], every: int | None = None):
        if not labels:
            return
        k = every or max(1, math.ceil(len(labels) / 6))
        idx = list(range(0, len(labels), k))
        if idx[-1] != len(labels) - 1 and len(labels) - 1 - idx[-1] >= k / 2:
            idx.append(len(labels) - 1)
        for i in idx:
            self.parts.append(f'<text x="{self.x(i):.1f}" y="{self.h - 8}" text-anchor="middle">'
                              f'{escape(labels[i])}</text>')

    def svg(self, label: str) -> str:
        return (f'<svg viewBox="0 0 {W} {self.h}" role="img" aria-label="{escape(label)}">'
                + "".join(self.parts) + "</svg>")


def _path(p: _Plot, ys, start=0) -> str:
    pts = " ".join(f"{p.x(start + i):.1f},{p.y(v):.1f}" for i, v in enumerate(ys))
    return pts


def _table(headers, rows, limit=400) -> str:
    rows = list(rows)
    more = f"<p>Showing the first {limit} of {len(rows)}.</p>" if len(rows) > limit else ""
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in r) + "</tr>"
                   for r in rows[:limit])
    return (f'<details class="vals"><summary>Show values</summary>{more}'
            f"<table><tr>{head}</tr>{body}</table></details>")


# ------------------------------------------------------------------ charts

def _chart_stream(d: dict) -> str:
    data, fit, locs = d["data"], d["fit"], d["locations"]
    p = _Plot(min(data + fit), max(data + fit), len(data))
    p.grid()
    p.parts.append(f'<polyline points="{_path(p, fit)}" fill="none" stroke="var(--s2)" '
                   f'stroke-width="2" stroke-linejoin="round"/>')
    for i, v in enumerate(data):
        p.parts.append(f'<circle class="hit" cx="{p.x(i):.1f}" cy="{p.y(v):.1f}" r="4" '
                       f'fill="var(--s1)" stroke="var(--surface)" stroke-width="2">'
                       f'<title>{escape(locs[i])}: {_fmt(v)} (generator {_fmt(fit[i])})</title></circle>')
    p.xlabels(locs)
    legend = ('<div class="legend"><span><i class="key-dot" style="background:var(--s1)"></i>'
              'Your values</span><span><i class="key-line" style="border-color:var(--s2)"></i>'
              f'Generator output, {escape(d["stream"])}, starting at value '
              f'{d["first_stream_value"]}</span></div>')
    table = _table(["Location", "Your value", "Generator value"],
                   zip(locs, map(_fmt, data), map(_fmt, fit)))
    return legend + p.svg("Your values plotted over the matching generator output") + table


def _chart_digits(d: dict) -> str:
    counts = d["counts"]
    n = sum(counts)
    exp = n / 10
    top = max(max(counts), exp)
    p = _Plot(0, top, 10, h=190, pad=0)
    p.ylo, p.yhi = 0, top * 1.12
    p.grid()
    inner = W - ML - MR
    slot = inner / 10
    bw = slot * 0.62
    base = p.y(0)
    for dgt, c in enumerate(counts):
        cx = ML + slot * (dgt + 0.5)
        x0, yt = cx - bw / 2, p.y(c)
        hgt = base - yt
        r = min(4, hgt / 2, bw / 2)
        if c > 0:
            path = (f"M{x0:.1f},{base:.1f} V{yt + r:.1f} Q{x0:.1f},{yt:.1f} {x0 + r:.1f},{yt:.1f} "
                    f"H{x0 + bw - r:.1f} Q{x0 + bw:.1f},{yt:.1f} {x0 + bw:.1f},{yt + r:.1f} "
                    f"V{base:.1f} Z")
            p.parts.append(f'<path class="hit" d="{path}" fill="var(--s1)">'
                           f'<title>Last digit {dgt}: {c} values ({100 * c / n:.1f}%; '
                           f'{exp:.1f} expected if even)</title></path>')
        p.parts.append(f'<text x="{cx:.1f}" y="{p.h - 8}" text-anchor="middle" class="lbl">{dgt}</text>')
    ye = p.y(exp)
    p.parts.append(f'<line x1="{ML}" x2="{W - MR}" y1="{ye:.1f}" y2="{ye:.1f}" stroke="var(--text-2)" '
                   f'stroke-width="1.5" stroke-dasharray="5 4"/>')
    legend = ('<div class="legend"><span><i class="key-dot" style="background:var(--s1);'
              'border-radius:2px"></i>Values ending in each digit</span><span>'
              '<i class="key-dash" style="border-color:var(--text-2)"></i>'
              f'Expected if digits were even ({exp:.1f} each)</span></div>')
    table = _table(["Last digit", "Values", "Share"],
                   [(i, c, f"{100 * c / n:.1f}%") for i, c in enumerate(counts)])
    return legend + p.svg("Count of values ending in each digit 0 to 9") + table


def _chart_duplicate(d: dict) -> str:
    out = ['<div class="legend"><span><i class="key-line" style="border-color:var(--muted)"></i>'
           'Surrounding values</span><span><i class="key-line" style="border-color:var(--s1)"></i>'
           'The repeated run</span></div>']
    rows = []
    for k, pnl in enumerate(d["panels"]):
        vals, locs = pnl["values"], pnl["locations"]
        a, b = pnl["run"]
        p = _Plot(min(vals), max(vals), len(vals), h=160)
        p.grid()
        p.parts.append(f'<polyline points="{_path(p, vals)}" fill="none" stroke="var(--muted)" '
                       f'stroke-width="1.5" stroke-linejoin="round"/>')
        p.parts.append(f'<polyline points="{_path(p, vals[a:b + 1], a)}" fill="none" stroke="var(--s1)" '
                       f'stroke-width="2.5" stroke-linejoin="round"/>')
        for i in range(a, b + 1):
            p.parts.append(f'<circle class="hit" cx="{p.x(i):.1f}" cy="{p.y(vals[i]):.1f}" r="4" '
                           f'fill="var(--s1)" stroke="var(--surface)" stroke-width="2">'
                           f'<title>{escape(locs[i])}: {_fmt(vals[i])}</title></circle>')
        p.xlabels(locs)
        out.append(f'<div class="panel-title">{"First" if k == 0 else "Second"} copy: '
                   f'{escape(pnl["name"])}</div>')
        out.append(p.svg(f"{'First' if k == 0 else 'Second'} copy of the repeated run"))
        if k == 0:
            first = (locs[a:b + 1], vals[a:b + 1])
        else:
            rows = [(la, _fmt(va), lb, _fmt(vb)) for la, va, lb, vb in
                    zip(first[0], first[1], locs[a:b + 1], vals[a:b + 1])]
    out.append(_table(["First copy", "Value", "Second copy", "Value"], rows))
    return "".join(out)


def _chart_range(d: dict) -> str:
    vals, locs, lo, hi = d["values"], d["locations"], d["lo"], d["hi"]
    bounds = [b for b in (lo, hi) if b is not None]
    p = _Plot(min(vals + bounds), max(vals + bounds), len(vals))
    p.grid()
    y_lo = p.y(lo) if lo is not None else p.h - MB
    y_hi = p.y(hi) if hi is not None else MT
    p.parts.append(f'<rect x="{ML}" y="{min(y_lo, y_hi):.1f}" width="{W - ML - MR}" '
                   f'height="{abs(y_lo - y_hi):.1f}" fill="var(--band)"/>')
    bad_rows = []
    r = 4 if len(vals) <= 300 else 2.5
    for i, v in enumerate(vals):
        bad = (lo is not None and v < lo) or (hi is not None and v > hi)
        if bad:
            bad_rows.append((locs[i], _fmt(v)))
            cx, cy = p.x(i), p.y(v)
            p.parts.append(f'<g class="hit"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" '
                           f'fill="var(--critical)" stroke="var(--surface)" stroke-width="2"/>'
                           f'<path d="M{cx - 2.5:.1f},{cy - 2.5:.1f} L{cx + 2.5:.1f},{cy + 2.5:.1f} '
                           f'M{cx + 2.5:.1f},{cy - 2.5:.1f} L{cx - 2.5:.1f},{cy + 2.5:.1f}" '
                           f'stroke="#fff" stroke-width="1.6"/>'
                           f'<title>{escape(locs[i])}: {_fmt(v)} (outside the allowed range)</title></g>')
        else:
            p.parts.append(f'<circle cx="{p.x(i):.1f}" cy="{p.y(v):.1f}" r="{r}" fill="var(--muted)">'
                           f'<title>{escape(locs[i])}: {_fmt(v)}</title></circle>')
    p.xlabels(locs)
    rng = (f"{_fmt(lo)} to {_fmt(hi)}" if lo is not None and hi is not None
           else f"at least {_fmt(lo)}" if lo is not None else f"at most {_fmt(hi)}")
    legend = ('<div class="legend"><span><i class="key-band"></i>Allowed range '
              f'({escape(rng)})</span><span><i class="key-dot" style="background:var(--muted)"></i>'
              'Values inside it</span><span><i class="key-dot" style="background:var(--critical)">'
              '</i>&times; Outside it</span></div>')
    return legend + p.svg("Column values against the allowed range") + _table(
        ["Location", "Value outside the range"], bad_rows)


def _chart_sds(d: dict) -> str:
    labels, sds, bands, ns, pooled = d["labels"], d["sds"], d["bands"], d["ns"], d["pooled"]
    lo = min(min(b[0] for b in bands), min(sds))
    hi = max(max(b[1] for b in bands), max(sds))
    pad = (hi - lo) * 0.05 or 1
    lo, hi = lo - pad, hi + pad
    left, row = 190, 30
    h = MT + row * len(labels) + 34
    xs = lambda v: left + (W - left - MR) * (v - lo) / (hi - lo)  # noqa: E731
    parts = []
    for t in _ticks(lo, hi):
        parts.append(f'<line x1="{xs(t):.1f}" x2="{xs(t):.1f}" y1="{MT}" y2="{h - 26}" stroke="var(--grid)"/>'
                     f'<text x="{xs(t):.1f}" y="{h - 10}" text-anchor="middle">{_fmt(t)}</text>')
    parts.append(f'<line x1="{xs(pooled):.1f}" x2="{xs(pooled):.1f}" y1="{MT}" y2="{h - 26}" '
                 f'stroke="var(--text-2)" stroke-width="1.5" stroke-dasharray="5 4"/>')
    for i, (lab, s, b, n) in enumerate(zip(labels, sds, bands, ns)):
        cy = MT + row * i + row / 2
        short = lab if len(lab) <= 28 else lab[:27] + "..."
        parts.append(f'<text x="{left - 10}" y="{cy + 4:.1f}" text-anchor="end" class="lbl">'
                     f'{escape(short)}<title>{escape(lab)}</title></text>')
        parts.append(f'<rect x="{xs(b[0]):.1f}" y="{cy - 6:.1f}" width="{xs(b[1]) - xs(b[0]):.1f}" '
                     f'height="12" rx="4" fill="var(--band)"/>')
        parts.append(f'<circle class="hit" cx="{xs(s):.1f}" cy="{cy:.1f}" r="5" fill="var(--s1)" '
                     f'stroke="var(--surface)" stroke-width="2"><title>{escape(lab)}: SD {_fmt(s)} '
                     f'(n = {n}); real samples would usually fall between {_fmt(b[0])} and '
                     f'{_fmt(b[1])}</title></circle>')
    legend = ('<div class="legend"><span><i class="key-dot" style="background:var(--s1)"></i>'
              'Reported SD</span><span><i class="key-band"></i>Range where 95% of real samples of '
              'that size would fall</span><span><i class="key-dash" style="border-color:var(--text-2)">'
              f'</i>Pooled SD ({_fmt(pooled)})</span></div>')
    svg = (f'<svg viewBox="0 0 {W} {h}" role="img" aria-label="Reported SDs against the range '
           f'expected for real samples">' + "".join(parts) + "</svg>")
    table = _table(["Group", "SD", "n", "Usual range for real samples"],
                   [(lab, _fmt(s), n, f"{_fmt(b[0])} to {_fmt(b[1])}")
                    for lab, s, n, b in zip(labels, sds, ns, bands)])
    return legend + svg + (
        '<p class="note">Real groups scatter across their bands. SDs that all sit close together, '
        'well inside the bands, are what makes this set unusual.</p>') + table


CHARTS = {"stream": _chart_stream, "digits": _chart_digits, "duplicate": _chart_duplicate,
          "range": _chart_range, "sds": _chart_sds}


# ------------------------------------------------------------------ page

def _card(f: Finding, anchor: str = "") -> str:
    details = "".join(f"<li>{escape(d)}</li>" for d in f.details)
    chart = ""
    if f.plot and f.plot.get("type") in CHARTS:
        try:
            chart = CHARTS[f.plot["type"]](f.plot)
        except (ValueError, ZeroDivisionError, KeyError):
            chart = ""
    strength = f'<div class="row"><span class="pill">{escape(f.strength)}</span></div>' if f.strength else ""
    note = f'<p class="note"><b>Check first:</b> {escape(f.note)}</p>' if f.note else ""
    meaning = _meaning(f)
    meaning = f'<p class="meaning"><b>What this means:</b> {escape(meaning)}</p>' if meaning else ""
    return (f'<div class="card lv-{f.level}" id="{anchor}"><div class="card-head"><div>'
            f'<div class="where">{escape(f.where)}</div>'
            f'<div class="summary">{escape(_cap(f.summary))}</div></div>{_badge(f.level)}</div>'
            + meaning
            + (f'<ul class="details">{details}</ul>' if details else "")
            + strength + chart + note + "</div>")


def _verdict(findings: list[Finding], anchors: dict) -> str:
    n = {lv: sum(1 for f in findings if f.level == lv) for lv in LEVELS}
    if n["strong"]:
        lv = "strong"
        head = "Some of these values were very likely not measured."
        text = (f"{n['strong']} finding{'s carry' if n['strong'] > 1 else ' carries'} strong evidence: "
                "patterns that real measurements practically never produce. Start with "
                f"{'these' if n['strong'] > 1 else 'this one'}.")
    elif n["moderate"]:
        lv = "moderate"
        head = "There are problems worth checking, but no strong evidence that values were invented."
        text = ("These findings can come from data-entry errors, rounding or reporting mistakes as "
                "well as from invented data. Each one needs a look at the original records.")
    elif n["weak"]:
        lv = "weak"
        head = "Only weak signals were found."
        text = ("Patterns like these also turn up in real data. They matter only alongside other "
                "evidence, so treat them as notes rather than problems.")
    else:
        return ('<div class="verdict lv-none"><div class="eyebrow">Conclusion</div>'
                '<div class="headline">No problems were found by these checks.</div>'
                '<p>This does not prove the data are real; it means none of the patterns these checks '
                'look for were found. Keep the raw files, and label anything simulated.</p></div>')
    counts = "".join(
        f'<span class="badge lv-{k}">{_icon(k)}{n[k]} {LEVELS[k][0].lower()}</span>'
        for k in LEVELS if n[k])
    ranked = sorted(findings, key=lambda f: LEVEL_ORDER[f.level])
    top = "".join(
        f'<li>{_badge(f.level)}<a href="#{anchors[id(f)]}">{escape(_cap(f.summary))}'
        f'<span class="w">{escape(f.where)}</span></a></li>' for f in ranked[:6])
    more = (f'<p class="note">and {len(ranked) - 6} more below.</p>' if len(ranked) > 6 else "")
    steps = []
    for f in ranked:
        step = NEXT.get(f.check)
        if step and step not in steps:
            steps.append(step)
    steps.append("If the data are your own, fix the problems and run the check again before you "
                 "submit. If they are someone else's, ask the authors before drawing conclusions: a "
                 "finding is a reason to look closer, not proof of misconduct.")
    nxt = "".join(f"<li>{escape(x)}</li>" for x in steps)
    return (f'<div class="verdict lv-{lv}"><div class="eyebrow">Conclusion</div>'
            f'<div class="headline">{escape(head)}</div><p>{escape(text)}</p>'
            f'<div class="counts">{counts}</div>'
            f'<h3>Findings, strongest first</h3><ol class="top">{top}</ol>{more}'
            f'<h3>What to do next</h3><ol class="next">{nxt}</ol></div>')


def render(findings: list[Finding], files: list[str], checks: list[str], extra: str = "") -> str:
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    present = [c for c in CHECK_TITLES if any(f.check == c for f in findings)]
    shown = [c for c in CHECK_TITLES if c in present or c in checks]
    anchors = {id(f): f"finding-{i + 1}" for i, f in enumerate(findings)}
    tiles = "".join(
        f'<a class="tile{" zero" if not n else ""}" href="#{c}"><div class="num">{n}</div>'
        f'<div class="lab">{escape(CHECK_TITLES[c][0])}</div></a>'
        for c in shown for n in [sum(1 for f in findings if f.check == c)])
    sections = []
    for c in present:
        group = sorted((f for f in findings if f.check == c), key=lambda f: LEVEL_ORDER[f.level])
        sections.append(f'<h2 id="{c}">{escape(CHECK_TITLES[c][1])} ({len(group)})</h2>'
                        + "".join(_card(f, anchors[id(f)]) for f in group))
    file_list = ", ".join(f"<code>{escape(x)}</code>" for x in files)
    names = ", ".join(CHECK_TITLES[c][0] if c in CHECK_TITLES else c for c in checks)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>verifymeasured report</title><style>{CSS}</style></head>
<body><div class="vm"><div class="wrap">
<h1>verifymeasured report</h1>
<p class="sub">{len(findings)} finding{"" if len(findings) == 1 else "s"} in {len(files)} file{"" if len(files) == 1 else "s"}</p>
<div class="meta">Files: {file_list}<br>Checks: {escape(names)}{escape(extra)}<br>
Made {now} with verifymeasured {__version__}</div>
{_verdict(findings, anchors)}
<div class="bycheck">By check</div>
<div class="tiles">{tiles}</div>
{"".join(sections)}
<footer><b>How to read this report</b>
<ul><li><b>Strong evidence</b> means a pattern real measurements practically never produce.
<b>Worth checking</b> means an error or an unlikely pattern that also has innocent explanations.
<b>Weak signal</b> means a pattern that real data sometimes shows too.</li>
<li>A finding is a reason to look closer, not proof of misconduct. Placeholders, unlabelled
simulations, data shown twice on purpose, rounding conventions and typos all trigger checks.
Read each "Check first" note.</li>
<li>Nothing flagged does not prove data are real; each check only rules out the problem it looks for.</li>
<li>Chances and p-values are rough guides, not exact probabilities.</li></ul>
</footer></div></div></body></html>
"""


def write_html(path: str, findings: list[Finding], files: list[str], checks: list[str],
               extra: str = "") -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render(findings, files, checks, extra))
