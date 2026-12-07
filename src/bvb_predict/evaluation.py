"""Honest evaluation (playbook ch. 5): probability metrics, not accuracy alone.

* log loss  - harsh on confident mistakes, the default objective
* Brier     - mean squared error of the probability vector
* RPS       - ranked probability score, respects the order H > D > A
* accuracy  - reported for completeness; draws make it a weak signal
"""

from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

CLASSES = ["H", "D", "A"]


def one_hot(y: pd.Series | np.ndarray) -> np.ndarray:
    y = np.asarray(y)
    return np.column_stack([(y == c).astype(float) for c in CLASSES])


def log_loss(y, p) -> float:
    p = np.clip(np.asarray(p, float), 1e-12, 1)
    return float(-np.mean(np.sum(one_hot(y) * np.log(p), axis=1)))


def brier(y, p) -> float:
    return float(np.mean(np.sum((np.asarray(p) - one_hot(y)) ** 2, axis=1)))


def rps(y, p) -> float:
    cp = np.cumsum(np.asarray(p), axis=1)[:, :-1]
    co = np.cumsum(one_hot(y), axis=1)[:, :-1]
    return float(np.mean(np.sum((cp - co) ** 2, axis=1) / (len(CLASSES) - 1)))


def accuracy(y, p) -> float:
    return float(np.mean(np.array(CLASSES)[np.argmax(p, axis=1)] == np.asarray(y)))


def score(y, p) -> dict[str, float]:
    return {"n": int(len(y)), "log_loss": log_loss(y, p), "brier": brier(y, p), "rps": rps(y, p),
            "accuracy": accuracy(y, p)}


def paired_bootstrap(diff: np.ndarray, n: int = 5000, seed: int = 0, level: float = 0.95) -> tuple[float, float, float]:
    """Mean of a per-match difference (e.g. log loss of model A minus model B) with a percentile interval.

    Resamples matches with replacement, so the interval reflects how many matches there are, not a
    normal approximation. Returns (mean, low, high)."""
    diff = np.asarray(diff, dtype=float)
    diff = diff[~np.isnan(diff)]
    if diff.size == 0:
        return float("nan"), float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    means = diff[rng.integers(0, diff.size, size=(n, diff.size))].mean(axis=1)
    alpha = (1 - level) / 2
    return float(diff.mean()), float(np.quantile(means, alpha)), float(np.quantile(means, 1 - alpha))


def calibration_table(y, p, bins: int = 10) -> pd.DataFrame:
    """Reliability data for every class: predicted vs observed frequency per bin."""
    rows = []
    oh = one_hot(y)
    edges = np.linspace(0, 1, bins + 1)
    for k, cls in enumerate(CLASSES):
        idx = np.clip(np.digitize(p[:, k], edges) - 1, 0, bins - 1)
        for b in range(bins):
            mask = idx == b
            if mask.sum() == 0:
                continue
            rows.append({"outcome": cls, "bin": b, "predicted": float(p[mask, k].mean()),
                         "observed": float(oh[mask, k].mean()), "n": int(mask.sum())})
    return pd.DataFrame(rows)


def best_weights(y, probas: dict[str, np.ndarray], step: float = 0.1) -> dict[str, float]:
    """Grid search ensemble weights on the simplex minimising log loss."""
    names = list(probas)
    grid = np.round(np.arange(0, 1 + 1e-9, step), 4)
    best, best_w = np.inf, None
    for combo in itertools.product(grid, repeat=len(names) - 1):
        last = 1 - sum(combo)
        if last < -1e-9:
            continue
        w = np.array([*combo, max(last, 0.0)])
        p = sum(wi * probas[n] for wi, n in zip(w, names))
        ll = log_loss(y, p)
        if ll < best:
            best, best_w = ll, w
    return {n: float(w) for n, w in zip(names, best_w)}


def blend(probas: dict[str, np.ndarray], weights: dict[str, float]) -> np.ndarray:
    p = sum(weights[n] * probas[n] for n in weights if weights[n] > 0)
    return p / p.sum(axis=1, keepdims=True)
