import random

import numpy as np
import pandas as pd
import pytest

from verifymeasured import Series
from verifymeasured.cli import main
from verifymeasured.digits import find_digit_problems
from verifymeasured.duplicates import find_duplicates
from verifymeasured.ranges import find_impossible, parse_rule
from verifymeasured.summary import check_table, grim, grimmer, sd_similarity_p


def col(values, title="", name=None, source="data.xlsx > Sheet1"):
    v = np.asarray(values, dtype=float)
    return Series(name or f"{source} > column {title}", v, [f"row {i + 1}" for i in range(len(v))],
                  title=title, source=source, kind="column")


def real(n, seed, mean=50.0, sd=10.0, dec=2):
    r = random.Random(seed)  # stands in for measured data
    return [round(r.gauss(mean, sd), dec) for _ in range(n)]


# ------------------------------------------------------------ duplicated runs

def test_real_columns_have_no_duplicates():
    cols = [col(real(200, s), f"c{s}") for s in range(5)]
    assert find_duplicates(cols) == []


def test_copied_block_is_found():
    a, b = real(40, 1), real(40, 2)
    b[20:30] = a[5:15]
    (f,) = find_duplicates([col(a, "A"), col(b, "B")])
    assert "10 values in a row appear twice (copied)" in f.summary
    assert f.details == ["data.xlsx > Sheet1 > column A: row 6 to row 15",
                         "data.xlsx > Sheet1 > column B: row 21 to row 30"]


def test_shifted_copy_is_found():
    a, b = real(40, 3), real(40, 4)
    b[10:18] = [round(v + 2.5, 2) for v in a[0:8]]
    (f,) = find_duplicates([col(a, "A"), col(b, "B")])
    assert "8 values in a row appear twice (copied with every value shifted by +2.5)" in f.summary


def test_time_points_and_likert_scores_are_not_flagged():
    t = list(range(0, 400, 10))
    r = random.Random(9)
    likert = [[r.randint(1, 5) for _ in range(150)] for _ in range(3)]
    cols = [col(t, "time"), col(t, "time again")] + [col(x, f"q{i}") for i, x in enumerate(likert)]
    assert find_duplicates(cols) == []


def test_whole_column_repeated_gets_a_note():
    a = real(30, 5)
    (f,) = find_duplicates([col(a, "A", source="f.xlsx > Fig2"), col(a, "A", source="f.xlsx > Fig3")])
    assert "same data in two panels" in f.note


# ------------------------------------------------------------ last digits

def test_real_measurements_pass_digit_test():
    cols = [col(real(400, s, dec=1), f"c{s}") for s in range(4)]
    assert find_digit_problems(cols) == []


def test_hand_typed_digits_fail():
    r = random.Random(11)
    weights = [6, 1, 2, 2, 1, 6, 1, 2, 2, 1]   # people favour 0 and 5
    vals = [r.randint(30, 90) + r.choices(range(10), weights)[0] / 10 for _ in range(300)]
    (f,) = find_digit_problems([col(vals, "typed")])
    assert "far from even" in f.summary and "most common: 0 and 5" in f.summary


def test_too_even_digits_are_noted():
    r = random.Random(12)
    vals = [r.randint(100, 900) * 10 + d for d in range(10) for _ in range(40)]
    (f,) = find_digit_problems([col(vals, "even")])
    assert "more even" in f.summary


def test_narrow_or_small_columns_are_skipped():
    r = random.Random(13)
    narrow = [round(5 + r.random() * 0.5, 1) for _ in range(500)]   # last digit not noise
    assert find_digit_problems([col(narrow, "n"), col(real(20, 1), "small")]) == []


# ------------------------------------------------------------ impossible values

def test_impossible_values_from_headers_and_rules():
    cols = [col([50, 104, 99], "% correct"), col([30, -3, 41], "Age"),
            col([-20, 150], "% change from baseline"), col([12, 80, 15], "IOP (mmHg)")]
    found = find_impossible(cols, [parse_rule("IOP=5:60")])
    assert [f.where.split("column ")[1] for f in found] == ["% correct", "Age", "IOP (mmHg)"]
    assert "104 at row 2" in found[0].details[0]


# ------------------------------------------------------------ GRIM / GRIMMER / SDs

def test_grim():
    assert grim("5.19", 28).status == "inconsistent"
    assert grim("5.18", 28).status == "consistent"
    assert grim("3.5", 25).status == "not testable"
    assert grim("2.41", 20, items=3).status == "inconsistent"


def test_grimmer_never_rejects_real_data():
    r = random.Random(14)
    for _ in range(2000):
        n = r.randint(3, 40)
        x = np.array([r.randint(1, 7) for _ in range(n)], float)
        if x.std() == 0:
            continue
        assert grimmer(f"{x.mean():.2f}", f"{x.std(ddof=1):.2f}", n) != "inconsistent"
    assert grimmer("3.40", "1.30", 5) == "inconsistent"   # mean is fine, SD is not


def test_sd_similarity():
    rng = np.random.default_rng(15)
    sds = [np.std(rng.normal(0, 2, 25), ddof=1) for _ in range(6)]
    assert sd_similarity_p(np.round(sds, 2), [25] * 6, 2) > 0.05
    assert sd_similarity_p([2.01, 2.02, 2.00, 2.01, 2.02, 2.01], [25] * 6, 2) < 0.001


def test_stats_table(tmp_path, capsys):
    t = tmp_path / "table1.csv"
    t.write_text("label,mean,sd,n,group,whole\n"
                 "control,5.19,1.20,28,A,yes\n"
                 "drug,3.40,1.30,5,B,yes\n"
                 "g1,4.50,2.01,30,C,\ng2,3.90,2.02,30,C,\ng3,4.20,2.00,30,C,\ng4,4.70,2.01,30,C,\n"
                 "g5,4.10,2.02,30,C,\n")
    found = check_table(t)
    assert [f.check for f in found] == ["GRIM", "GRIMMER", "similar-SDs"]
    assert main(["stats", str(t)]) == 1
    assert [f.check for f in check_table(t, whole_numbers=True)].count("GRIMMER") > 1
    assert main(["grim", "--mean", "3.48", "--n", "25"]) == 0
    assert main(["grim", "--mean", "3.47", "--n", "25"]) == 1
    assert "IMPOSSIBLE" in capsys.readouterr().out


# ------------------------------------------------------------ whole command

def test_cli_runs_all_checks_on_one_file(tmp_path, capsys):
    np.random.seed(42)
    a = real(60, 21)
    b = real(60, 22)
    b[30:40] = a[0:10]
    df = pd.DataFrame({"Accuracy (%)": real(60, 23, 80, 8) [:59] + [112.0],
                       "A": a, "B": b,
                       "fake": list(np.round(10 + 2 * np.random.randn(60), 3))})
    f = tmp_path / "source.xlsx"
    df.to_excel(f, index=False)
    assert main([str(f), "--seeds", "42", "--report", str(tmp_path / "r.csv")]) == 1
    out = capsys.readouterr().out
    assert "=== Values that match a random number generator (1) ===" in out
    assert "=== Runs of values that appear twice (1) ===" in out
    assert "=== Impossible values (1) ===" in out
    report = pd.read_csv(tmp_path / "r.csv")
    assert sorted(report.check) == ["duplicate-run", "impossible-value", "random-stream"]
    assert main([str(f), "--checks", "ranges", "--no-default-ranges"]) == 0


def test_sd_groups_option(tmp_path):
    rng = np.random.default_rng(16)
    data = {}
    for i in range(5):
        z = rng.normal(size=30)
        data[f"group{i}"] = np.round(10 + i + 2 * (z - z.mean()) / z.std(ddof=1), 3)
    f = tmp_path / "groups.csv"
    pd.DataFrame(data).to_csv(f, index=False)
    assert main([str(f), "--checks", "ranges"]) == 0
    assert main([str(f), "--checks", "ranges", "--sd-groups"]) == 1


# ------------------------------------------------------------ HTML report

def test_html_report(tmp_path):
    np.random.seed(42)
    a, b = real(60, 31), real(60, 32)
    b[30:40] = a[0:10]
    evil = '<script>alert("x")</script> %'
    df = pd.DataFrame({"A": a, "B": b, evil: real(59, 33, 80, 8) + [140.0],
                       "fake": list(np.round(10 + 2 * np.random.randn(60), 3))})
    f = tmp_path / "source.xlsx"
    df.to_excel(f, index=False)
    out = tmp_path / "report.html"
    assert main([str(f), "--seeds", "42", "--html", str(out)]) == 1
    html = out.read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>")
    assert html.count('role="img"') == 4  # charts: stream, two duplicate panels, range
    assert "Conclusion" in html and "What this means:" in html
    assert "<script" not in html              # header text is escaped, page has no scripts
    assert "&lt;script&gt;" in html
    assert "Show values" in html and "Check first:" in html


def test_html_report_for_stats_and_clean_data(tmp_path):
    t = tmp_path / "t.csv"
    t.write_text("label,mean,sd,n,group\n"
                 "g1,4.50,2.01,30,C\ng2,3.90,2.02,30,C\ng3,4.20,2.00,30,C\ng4,4.70,2.01,30,C\n")
    out = tmp_path / "s.html"
    assert main(["stats", str(t), "--html", str(out)]) == 1
    assert "Reported SD" in out.read_text(encoding="utf-8")
    clean = tmp_path / "clean.csv"
    pd.DataFrame({"x": real(300, 34)}).to_csv(clean, index=False)
    out2 = tmp_path / "c.html"
    assert main([str(clean), "--seeds", "42", "--html", str(out2)]) == 0
    assert "No problems were found by these checks." in out2.read_text(encoding="utf-8")
