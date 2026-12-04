"""Rank Week 8 lead-lag candidates using session-level train/validation splits."""
import argparse
import time
from pathlib import Path

import duckdb
import numpy as np


SYMBOLS = ("AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "NFLX", "AMD")
LAGS = range(1, 11)


def analyze(root):
    start = time.perf_counter()
    connection = duckdb.connect()
    totals = np.zeros((2, len(LAGS), 9, 9, 6))
    samples = []
    for book in sorted(root.glob("books/session=*/*.parquet")):
        session = int(book.parent.name.split("=")[1])
        rows = connection.execute(
            "SELECT tick, symbol, mark FROM read_parquet(?) WHERE symbol IN ?",
            [str(book), SYMBOLS],
        ).fetchnumpy()
        events = connection.execute(
            "SELECT DISTINCT tick FROM read_parquet(?) WHERE event = 'CALENDAR_EVENT'",
            [str(root / "events" / f"session_{session:04d}.parquet")],
        ).fetchall()
        prices = np.full((int(rows["tick"].max()) + 1, len(SYMBOLS)), np.nan)
        for col, symbol in enumerate(SYMBOLS):
            matches = rows["symbol"] == symbol
            prices[rows["tick"][matches], col] = rows["mark"][matches]
        returns = np.diff(np.log(prices), axis=0, prepend=np.nan)
        eligible = np.isfinite(returns).all(axis=1)
        eligible[:41] = False
        for (tick,) in events:
            eligible[max(0, tick - 59):tick + 60] = False
        validation = int(session % 5 == 0)
        samples.append((validation, returns, eligible))
        for lag in LAGS:
            valid = eligible[:-lag] & eligible[lag:]
            x = returns[:-lag][valid]
            y = returns[lag:][valid]
            stats = totals[validation, lag - 1]
            stats[..., 0] += len(x)
            stats[..., 1] += x.sum(axis=0)[:, None]
            stats[..., 2] += y.sum(axis=0)[None, :]
            stats[..., 3] += (x * x).sum(axis=0)[:, None]
            stats[..., 4] += (y * y).sum(axis=0)[None, :]
            stats[..., 5] += x.T @ y

    n, sx, sy, xx, yy, xy = np.moveaxis(totals, -1, 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        cross = xy - sx * sy / n
        variance_x = xx - sx * sx / n
        corr = cross / np.sqrt(variance_x * (yy - sy * sy / n))
        beta = cross / variance_x
    candidates = sorted(
        ((abs(corr[0, lag - 1, i, j]), lag, i, j)
         for lag in LAGS for i in range(9) for j in range(9)
         if i != j and np.isfinite(corr[0, lag - 1, i, j])),
        reverse=True,
    )
    for _, lag, i, j in candidates[:8]:
        idx = (lag - 1, i, j)
        sign = np.sign(beta[(0, *idx)])
        training_moves = np.concatenate([
            np.abs(ret[valid, i]) for split, ret, valid in samples if split == 0
        ])
        threshold = np.quantile(training_moves, 0.99)
        hits = count = 0
        for split, ret, valid in samples:
            if split:
                selected = valid[:-lag] & valid[lag:] & (np.abs(ret[:-lag, i]) >= threshold)
                hits += np.count_nonzero(sign * ret[:-lag, i][selected] * ret[lag:, j][selected] > 0)
                count += np.count_nonzero(selected)
        print(f"{SYMBOLS[i]} -> {SYMBOLS[j]} lag={lag} "
              f"corr={corr[(0, *idx)]:+.4f}/{corr[(1, *idx)]:+.4f} "
              f"beta={beta[(0, *idx)]:+.4f}/{beta[(1, *idx)]:+.4f} "
              f"threshold={threshold:.6f} hits={hits}/{count} "
              f"pairs={int(n[(0, *idx)])}/{int(n[(1, *idx)])}")
    print(f"{len(samples)} sessions in {time.perf_counter() - start:.2f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("history", type=Path)
    analyze(parser.parse_args().history)
