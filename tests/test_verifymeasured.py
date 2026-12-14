import random

import numpy as np
import pandas as pd
import pytest

from verifymeasured import Series, StreamIndex, builtin_streams, scan_series
from verifymeasured.cli import main
from verifymeasured.io import load_series


@pytest.fixture(scope="module")
def index():
    return StreamIndex(builtin_streams([0, 1, 42, 1234], 5000), window=10)


def _series(values):
    v = np.asarray(values, dtype=float)
    return Series("test", v, [f"row {i + 1}" for i in range(len(v))])


def _noise(n, seed=987_654_321):
    # stands in for real measurements: a seed and generator not in the scan list
    r = random.Random(seed)
    return [round(r.uniform(2.0, 5.0), 3) for _ in range(n)]


def test_vo2_example_from_article(index):
    np.random.seed(42)
    vo2 = 3.58 + 0.25 * np.random.randn(15)
    data = _noise(7) + list(vo2) + _noise(5, seed=5)
    (m,) = scan_series(_series(data), index)
    assert m.stream == "numpy-legacy randn (seed 42)"
    assert (m.data_start, m.length, m.stream_start) == (7, 15, 0)
    assert m.offset == pytest.approx(3.58) and m.scale == pytest.approx(0.25)
    assert m.log10_chance < -50


def test_rounded_negative_scale_mid_stream_matlab_rand(index):
    s = np.random.RandomState(5489).random_sample(3000)  # MATLAB: rng(0); rand
    data = np.round(12.0 - 40.0 * s[1500:1560], 4)
    (m,) = scan_series(_series(data), index)
    assert m.stream == "matlab rand (twister) (seed 0)"
    assert (m.stream_start, m.length) == (1500, 60)
    assert m.scale == pytest.approx(-40.0, rel=1e-4)


def test_generator_api_two_decimals(index):
    data = np.round(np.random.default_rng(1234).normal(50, 10, 40), 2)
    (m,) = scan_series(_series(data), index)
    assert m.stream.startswith("numpy-Generator normal (seed 1234)")


def test_python_random(index):
    r = random.Random(1)
    data = [round(r.gauss(0, 1) * 7 + 100, 3) for _ in range(25)]
    (m,) = scan_series(_series(data), index)
    assert m.stream == "python random.gauss (seed 1)"


def test_real_looking_data_has_no_match(index):
    assert scan_series(_series(_noise(2000)), index) == []


def test_short_run_not_reported(index):
    np.random.seed(0)
    data = _noise(10) + list(np.round(np.random.randn(6), 4)) + _noise(10, seed=3)
    assert scan_series(_series(data), index) == []


def test_excel_and_cli(tmp_path, capsys):
    np.random.seed(42)
    angles = np.round(30 * np.random.randn(78), 4)
    df = pd.DataFrame({"title": ["Fig 2h source data", "direction angles"] + list(angles)})
    xlsx = tmp_path / "source.xlsx"
    df.to_excel(xlsx, index=False, header=False)
    (s,) = load_series(xlsx)
    assert "direction angles" in s.name and s.locations[0] == "A3"
    assert main([str(xlsx), "--seeds", "42", "--report", str(tmp_path / "r.csv")]) == 1
    out = capsys.readouterr().out
    assert "A3 to A80; stream values 1 to 78" in out
    clean = tmp_path / "clean.csv"
    pd.DataFrame({"x": _noise(300)}).to_csv(clean, index=False)
    assert main([str(clean), "--seeds", "42"]) == 0


def test_streams_dir(tmp_path, capsys):
    # stands in for a MATLAB/R export: one value per line, named <gen>__seed<k>.csv
    sdir = tmp_path / "matlab_streams"
    sdir.mkdir()
    stream = np.random.default_rng(777_000).standard_normal(3000)
    (sdir / "matlab_randn__seed0.csv").write_text("\n".join(f"{v:.17g}" for v in stream))
    data = tmp_path / "angles.csv"
    data.write_text("angle\n" + "\n".join(f"{v:.4f}" for v in np.round(30 * stream[1158:1236], 4)))
    assert main([str(data), "--seeds", "1", "--generators", "python random.random",
                 "--streams-dir", str(sdir)]) == 1
    out = capsys.readouterr().out
    assert "x matlab randn (seed 0)" in out and "stream values 1159 to 1236" in out
    assert "(angle)" in out
