"""Week 9 model: predict the sign of the next 10-tick mid move, split by session.

    python scripts/w9_model.py TRAIN.jsonl.gz TEST.jsonl.gz [TEST.jsonl.gz ...]

Trains a logistic regression on one recorded session and scores it, untouched,
on later ones, next to three one-line baselines. Writes phase5/ml/results.md.
This is an offline study made after the finale. It did not trade on Dec 3.
"""

from __future__ import annotations

import gzip
import json
import math
import pathlib
import sys
from collections import defaultdict

import numpy as np

SYMBOLS = ("MSFT", "INTC", "AAPL", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "NFLX", "AMD")
FEATURES = ("depth imbalance", "microprice tilt", "relative spread",
            "1-tick return", "5-tick return", "20-tick return")
HORIZON, LOOKBACK, L2 = 10, 20, 1.0
OUT = pathlib.Path(__file__).resolve().parent.parent / "phase5" / "ml" / "results.md"


def load(path: str) -> dict[str, list[tuple]]:
    """symbol -> [(tick, mid, imbalance, tilt, spread)], last two-sided book per tick."""
    books: dict[str, dict[int, tuple]] = defaultdict(dict)
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt") as lines:
        for line in lines:
            record = json.loads(line)
            msg = record["msg"]
            if msg.get("type") != "book_snapshot" or msg["symbol"] not in SYMBOLS:
                continue
            if not msg["bids"] or not msg["asks"]:
                continue
            bid, ask = msg["bids"][0][0], msg["asks"][0][0]
            if not 0 < bid < ask:
                continue
            mid = (bid + ask) / 2
            depth_bid = sum(q for _, q in msg["bids"])
            depth_ask = sum(q for _, q in msg["asks"])
            tilt = 2 * (msg["microprice"] - bid) / (ask - bid) - 1
            books[msg["symbol"]][record["tick"]] = (
                mid, (depth_bid - depth_ask) / (depth_bid + depth_ask),
                float(np.clip(tilt, -1, 1)), (ask - bid) / mid)
    return {s: [(t, *v) for t, v in sorted(rows.items())] for s, rows in books.items()}


def dataset(books: dict[str, list[tuple]]) -> tuple[np.ndarray, np.ndarray]:
    """Features known at tick t, and the log mid return from t to t + HORIZON.

    One row every HORIZON ticks per symbol, so labels never overlap. Rows whose
    look-back, look-ahead or current tick is missing are dropped, not filled.
    """
    x, y = [], []
    for rows in books.values():
        by_tick = {r[0]: r[1:] for r in rows}
        for t in range(rows[0][0] + LOOKBACK, rows[-1][0] - HORIZON + 1, HORIZON):
            needed = [by_tick.get(t - lag) for lag in (0, 1, 5, 20)]
            ahead = by_tick.get(t + HORIZON)
            if ahead is None or any(n is None for n in needed):
                continue
            mid, imbalance, tilt, spread = needed[0]
            x.append([imbalance, tilt, spread]
                     + [math.log(mid / n[0]) for n in needed[1:]])
            y.append(math.log(ahead[0] / mid))
    return np.array(x), np.array(y)


def fit(x: np.ndarray, up: np.ndarray, steps: int = 50) -> np.ndarray:
    """L2 logistic regression by Newton's method; column 0 is the intercept."""
    design = np.c_[np.ones(len(x)), x]
    weights = np.zeros(design.shape[1])
    ridge = L2 * np.diag([0.0] + [1.0] * x.shape[1])
    for _ in range(steps):
        p = 1 / (1 + np.exp(-design @ weights))
        gradient = design.T @ (p - up) + ridge @ weights
        hessian = (design * (p * (1 - p))[:, None]).T @ design + ridge
        weights -= np.linalg.solve(hessian, gradient)
    return weights


def hits(predicted: np.ndarray, actual: np.ndarray) -> tuple[float, float, int]:
    """(hit rate, standard error, n) over rows where the prediction takes a side."""
    side = predicted != 0
    right = np.sign(predicted[side]) == np.sign(actual[side])
    rate = right.mean()
    return rate, math.sqrt(rate * (1 - rate) / len(right)), len(right)


def main(train_path: str, test_paths: list[str]) -> None:
    x_train, y_train = dataset(load(train_path))
    x_train, y_train = x_train[y_train != 0], y_train[y_train != 0]
    mean, std = x_train.mean(axis=0), x_train.std(axis=0)   # training session only
    weights = fit((x_train - mean) / std, (y_train > 0).astype(float))

    def score(x: np.ndarray) -> np.ndarray:
        return np.c_[np.ones(len(x)), (x - mean) / std] @ weights

    majority = 1.0 if (y_train > 0).mean() >= 0.5 else -1.0
    models = {
        "Logistic regression": score,
        "Baseline: majority class of the training session": lambda x: np.full(len(x), majority),
        "Baseline: momentum (sign of the 5-tick return)": lambda x: np.sign(x[:, 4]),
        "Baseline: depth imbalance sign (the finale rule)": lambda x: np.sign(x[:, 0]),
    }
    lines = ["# Week 9 model: results", "",
             f"Trained on `{pathlib.Path(train_path).name}` ({len(y_train)} rows; the mid rose in "
             f"{(y_train > 0).mean():.1%}). Rows with no move are dropped."]
    for path in test_paths:
        x, y = dataset(load(path))
        x, y = x[y != 0], y[y != 0]
        sided = x[:, 4] != 0                    # rows where momentum takes a side
        lines += ["", f"## Test: `{pathlib.Path(path).name}`", "",
                  f"{len(y)} rows; the mid rose in {(y > 0).mean():.1%}. Median absolute {HORIZON}-tick move "
                  f"{np.median(np.abs(y)) * 1e4:.1f} bp, median quoted spread {np.median(x[:, 2]) * 1e4:.1f} bp.", "",
                  "| Predictor | Train hit rate | Test hit rate | Std. error | Test rows | Hit rate on momentum's rows |",
                  "|---|---:|---:|---:|---:|---:|"]
        for name, predict in models.items():
            inside, _, _ = hits(predict(x_train), y_train)
            rate, error, n = hits(predict(x), y)
            lines.append(f"| {name} | {inside:.1%} | {rate:.1%} | {error:.1%} | {n} "
                         f"| {hits(predict(x[sided]), y[sided])[0]:.1%} |")
    lines += ["", "## Weights", "", "| Feature (standardised) | Weight |", "|---|---:|"]
    lines += [f"| {name} | {w:+.3f} |" for name, w in zip(FEATURES, weights[1:])]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n")
    print(OUT.read_text())


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
