import math

import numpy as np

Z_95 = 1.96
BOOTSTRAP_SAMPLES = 2000
DIGITS = 3


def mean(values) -> float:
    return round(float(np.mean(values)), DIGITS) if len(values) else 0.0


def wilson(flags) -> list[float]:
    n = len(flags)
    if not n:
        return [0.0, 0.0]
    p = sum(bool(f) for f in flags) / n
    denominator = 1 + Z_95**2 / n
    centre = (p + Z_95**2 / (2 * n)) / denominator
    half = Z_95 * math.sqrt(p * (1 - p) / n + Z_95**2 / (4 * n**2)) / denominator
    return [round(max(0.0, centre - half), DIGITS), round(min(1.0, centre + half), DIGITS)]


def bootstrap(values, seed: int = 0) -> list[float]:
    if not len(values):
        return [0.0, 0.0]
    samples = np.random.default_rng(seed).choice(np.asarray(values, dtype=float), size=(BOOTSTRAP_SAMPLES, len(values)))
    means = samples.mean(axis=1)
    return [round(float(np.percentile(means, 2.5)), DIGITS), round(float(np.percentile(means, 97.5)), DIGITS)]


def interval(values) -> list[float]:
    return wilson(values) if all(v in (0, 1) for v in values) else bootstrap(values)


def with_interval(summary: dict, key: str, values) -> None:
    summary[key] = mean(values)
    summary[f"{key}_ci95"] = interval(values)


def mcnemar(first, second) -> float:
    only_first = sum(bool(a) and not bool(b) for a, b in zip(first, second))
    only_second = sum(bool(b) and not bool(a) for a, b in zip(first, second))
    n = only_first + only_second
    if not n:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(only_first, only_second) + 1)) / 2**n
    return round(min(1.0, 2 * tail), DIGITS)
