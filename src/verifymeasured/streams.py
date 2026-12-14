"""Reference streams: what common random number generators produce from common seeds.

Every stream here is the *standardized* output of one generator call (for example
``np.random.randn``). The matcher allows any offset and scale, so
``np.random.normal(3.58, 0.25, n)`` and ``3.58 + 0.25 * np.random.randn(n)`` are
both caught by the single ``numpy-legacy randn`` stream.
"""

from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import numpy as np

DEFAULT_SEEDS = [
    0, 1, 2, 3, 4, 5, 7, 10, 11, 12, 13, 21, 42, 69, 100, 123, 321, 333, 777,
    999, 1000, 1024, 1234, 1337, 2020, 2021, 2022, 2023, 2024, 2025, 2026,
    3407, 4321, 9999, 12345, 31415, 54321, 123456,
]


@dataclass
class Stream:
    generator: str   # e.g. "numpy-legacy randn"
    seed: object     # int, or a label for imported streams
    values: np.ndarray

    @property
    def label(self) -> str:
        return f"{self.generator} (seed {self.seed})"


def _numpy_legacy_randn(seed, n):
    return np.random.RandomState(seed).standard_normal(n)


def _numpy_legacy_rand(seed, n):
    return np.random.RandomState(seed).random_sample(n)


def _numpy_gen_normal(seed, n):
    return np.random.default_rng(seed).standard_normal(n)


def _numpy_gen_random(seed, n):
    return np.random.default_rng(seed).random(n)


def _py_gauss(seed, n):
    r = random.Random(seed)
    return np.array([r.gauss(0.0, 1.0) for _ in range(n)])


def _py_normalvariate(seed, n):
    r = random.Random(seed)
    return np.array([r.normalvariate(0.0, 1.0) for _ in range(n)])


def _py_random(seed, n):
    r = random.Random(seed)
    return np.array([r.random() for _ in range(n)])


def _matlab_rand(seed, n):
    # MATLAB's default generator is the Mersenne Twister with the same seeding and
    # 53-bit doubles as NumPy's legacy RandomState; rng(0)/rng('default') maps to
    # the reference seed 5489. Verified: rng(0); rand -> 0.8147, rng(42); rand -> 0.3745.
    return np.random.RandomState(5489 if seed == 0 else seed).random_sample(n)


def _torch_randn(seed, n):
    import torch  # optional
    g = torch.Generator().manual_seed(seed)
    return torch.randn(n, generator=g, dtype=torch.float64).numpy()


def _torch_rand(seed, n):
    import torch  # optional
    g = torch.Generator().manual_seed(seed)
    return torch.rand(n, generator=g, dtype=torch.float64).numpy()


BUILTIN: dict[str, Callable[[int, int], np.ndarray]] = {
    "numpy-legacy randn": _numpy_legacy_randn,      # np.random.seed(s); randn/normal
    "numpy-legacy rand": _numpy_legacy_rand,        # np.random.seed(s); rand/uniform
    "numpy-Generator normal": _numpy_gen_normal,    # np.random.default_rng(s).normal
    "numpy-Generator random": _numpy_gen_random,    # np.random.default_rng(s).random/uniform
    "python random.gauss": _py_gauss,
    "python random.normalvariate": _py_normalvariate,
    "python random.random": _py_random,             # random.random/uniform
    "matlab rand (twister)": _matlab_rand,          # rng(s); rand
}

try:  # PyTorch streams are added only when torch is installed
    import torch  # noqa: F401
    BUILTIN["torch randn (cpu)"] = _torch_randn
    BUILTIN["torch rand (cpu)"] = _torch_rand
except ImportError:
    pass


def builtin_streams(seeds: Iterable[int], length: int,
                    generators: Iterable[str] | None = None) -> list[Stream]:
    names = list(generators) if generators else list(BUILTIN)
    out = []
    for name in names:
        if name not in BUILTIN:
            raise ValueError(f"unknown generator {name!r}; choose from {list(BUILTIN)}")
        for s in seeds:
            out.append(Stream(name, s, np.asarray(BUILTIN[name](s, length), dtype=float)))
    return out


def load_stream_dir(folder: str | Path) -> list[Stream]:
    """Load streams exported by helpers/export_matlab_streams.m or export_r_streams.R.

    Each CSV has a header ``generator,seed`` row followed by one value per line,
    or is a plain column of numbers named ``<generator>__seed<k>.csv``.
    """
    out = []
    for path in sorted(Path(folder).glob("*.csv")):
        with open(path, newline="") as fh:
            rows = [r for r in csv.reader(fh) if r]
        gen, seed = path.stem, "?"
        if "__seed" in path.stem:
            gen, seed = path.stem.split("__seed", 1)
            gen = gen.replace("_", " ")
        start = 0
        try:
            float(rows[0][0])
        except ValueError:
            start = 1
        vals = np.array([float(r[0]) for r in rows[start:]])
        out.append(Stream(gen, seed, vals))
    return out
