"""Week 9: learn what the desk's small prints announce.

    pip install duckdb pyarrow scikit-learn
    PYTHONPATH=engine:. python scripts/w9_tells.py week09_history [FINALE.jsonl.gz ...]

Split by session: 0-139 train, 140-199 test. The label is the desk's own next
order, not the price: a large order shows as three equal child orders on one
side, starting three ticks after the tell. Two models are compared with the
baselines of w9_starter.py: gradient boosting on every feature, and the lookup
table the bot uses (team/tells.py), which is counted from the training sessions
and must match the shipped one. Writes phase5/ml/results.md.
"""

from __future__ import annotations

import gzip
import json
import math
import pathlib
import sys
from collections import defaultdict

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from team.tells import DESK, MAX_TELL, TELL_TABLE

OUT = pathlib.Path(__file__).resolve().parent.parent / "phase5" / "ml" / "results.md"
TRAIN_SESSIONS = 140
FEATURES = ["size", "same_side", "gap", "desk_position", "momentum_10", "imbalance"]


def large_order(ticks, shares, sides, i: int) -> int:
    """+1 or -1 if the desk works a large order right after print i, else 0."""
    first, last = np.searchsorted(ticks, [ticks[i] + 3, ticks[i] + 7])
    for side in (1, -1):
        children = [shares[j] for j in range(first, last) if sides[j] == side and shares[j] > MAX_TELL]
        if len(children) >= 3 and len(set(children[:3])) == 1:
            return side
    return 0


def net_flow(ticks, shares, sides, i: int) -> int:
    """Sign of everything the desk trades 3 to 6 ticks after print i."""
    first, last = np.searchsorted(ticks, [ticks[i] + 3, ticks[i] + 7])
    return int(np.sign((shares[first:last] * sides[first:last]).sum()))


def tells(desk: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """One row per tell. `desk` has one row per tick and side, shares summed.

    Every feature uses the tell itself or earlier prints; only the two labels,
    `order` and `flow`, look ahead. All sides are relative to the tell's side.
    """
    rows = []
    for key, group in desk.groupby(keys, sort=False):
        ticks, shares, sides = (group[c].to_numpy() for c in ("tick", "shares", "side"))
        held, previous = np.r_[0, np.cumsum(shares * sides)], 0
        for i in np.flatnonzero(shares <= MAX_TELL):
            if previous:
                rows.append((*key, ticks[i], sides[i], shares[i], int(previous == sides[i]),
                             ticks[i] - ticks[i - 1] if i else 999, held[i] * sides[i],
                             large_order(ticks, shares, sides, i) * sides[i],
                             net_flow(ticks, shares, sides, i) * sides[i]))
            previous = sides[i]
    return pd.DataFrame(rows, columns=[*keys, "tick", "side", "size", "same_side", "gap",
                                       "desk_position", "order", "flow"])


def history(root: str) -> pd.DataFrame:
    """Tells of all 200 sessions with the market features joined on."""
    db = duckdb.connect()
    desk = db.execute(f"""
        SELECT CAST(session AS INT) AS session, symbol, tick, side, sum(quantity) AS shares FROM (
            SELECT *, CASE WHEN buyer_id = '{DESK}' THEN 1 ELSE -1 END AS side
            FROM read_parquet('{root}/trades/*.parquet')
            WHERE buyer_id = '{DESK}' OR seller_id = '{DESK}')
        GROUP BY ALL ORDER BY session, symbol, tick, side""").df()
    market = db.execute(f"""
        SELECT CAST(session AS INT) AS session, symbol, tick,
               mark / lag(mark, 10) OVER w - 1 AS momentum_10,
               lag((bid_qty1 - ask_qty1) / (bid_qty1 + ask_qty1)) OVER w AS imbalance
        FROM read_parquet('{root}/books/*/*.parquet', hive_partitioning = 1)
        WINDOW w AS (PARTITION BY session, symbol ORDER BY tick)""").df()
    table = tells(desk, ["session", "symbol"]).merge(market, on=["session", "symbol", "tick"], how="left")
    for name in ("momentum_10", "imbalance"):
        table[name] *= table["side"]
    return table


def learn_table(train: pd.DataFrame) -> dict[int, tuple[int, int]]:
    """The most common outcome for each size, for same and for opposite side."""
    best = train.groupby(["size", "same_side"])["order"].agg(lambda x: x.value_counts().idxmax())
    return {size: (int(best[size, 1]), int(best[size, 0])) for size in range(1, MAX_TELL + 1)}


def look_up(table: pd.DataFrame) -> np.ndarray:
    return np.array([TELL_TABLE[size][0 if same else 1]
                     for size, same in zip(table["size"], table["same_side"])])


def rate(predicted: np.ndarray, actual: pd.Series) -> tuple[float, float, int]:
    """Hit rate where an order came and the predictor took a side."""
    actual = actual.to_numpy()
    sided = (np.nan_to_num(predicted) != 0) & (actual != 0)
    hit = float((np.sign(predicted[sided]) == actual[sided]).mean())
    return hit, math.sqrt(hit * (1 - hit) / sided.sum()), int(sided.sum())


def finale(paths: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(tells, marks) from the venue's recording of Dec 3."""
    prints, marks = defaultdict(int), []
    for path in paths:
        with gzip.open(path, "rt") as lines:
            for line in lines:
                record = json.loads(line)
                m = record["msg"]
                if m["type"] == "book_snapshot":
                    marks.append((m["symbol"], record["tick"], m["ref_price"]))
                elif m["type"] == "trade_execution" and DESK in (m["buyer_id"], m["seller_id"]):
                    prints[m["symbol"], record["tick"], 1 if m["buyer_id"] == DESK else -1] += m["quantity"]
    desk = pd.DataFrame([(*k, q) for k, q in sorted(prints.items())], columns=["symbol", "tick", "side", "shares"])
    return tells(desk, ["symbol"]), pd.DataFrame(marks, columns=["symbol", "tick", "mark"])


def main(root: str, recordings: list[str]) -> None:
    data = history(root)
    train, test = (data[data.session < TRAIN_SESSIONS], data[data.session >= TRAIN_SESSIONS])
    learned = learn_table(train)
    assert learned == TELL_TABLE, f"team/tells.py is out of date: {learned}"
    boosted = HistGradientBoostingClassifier(random_state=0).fit(train[FEATURES], train["order"])
    chance = boosted.predict_proba(test[FEATURES])
    up, down = (chance[:, list(boosted.classes_).index(k)] for k in (1, -1))
    predictors = [("Lookup table: size and same or opposite side (in the bot)", look_up(test)),
                  ("Gradient boosting on all six features", up - down),
                  ("Baseline: follow the tell's side", np.ones(len(test))),
                  ("Baseline: 10-tick momentum", test["momentum_10"].to_numpy()),
                  ("Our finale rule: order-book imbalance", test["imbalance"].to_numpy())]
    lines = ["# Week 9 model: what the desk's tells announce", "",
             f"200 simulated sessions, split by session: {TRAIN_SESSIONS} train ({len(train):,} tells), "
             f"{200 - TRAIN_SESSIONS} test ({len(test):,} tells). A large order follows "
             f"{(test.order != 0).mean():.0%} of test tells.", "",
             "| Predictor, on test sessions | Hit rate | Std. error | Tells scored |", "|---|---:|---:|---:|"]
    for name, predicted in predictors:
        hit, error, n = rate(predicted, test["order"])
        lines.append(f"| {name} | {hit:.1%} | {error:.1%} | {n:,} |")
    quiet = look_up(test) == 0
    lines += ["", f"The table also says when nothing is coming. It was right on "
              f"{(test.order[quiet] == 0).mean():.0%} of the {quiet.sum():,} tells it calls empty.", "",
              "## The rule", "", "| Tell size | Same side as the previous tell | Opposite side |", "|---|---|---|"]
    words = {1: "follow", -1: "go against", 0: "nothing coming"}
    lines += [f"| {size} | {words[same]} | {words[other]} |" for size, (same, other) in TELL_TABLE.items()]
    if recordings:
        live, marks = finale(recordings)
        predicted = look_up(live)
        prices = {s: g.drop_duplicates("tick", keep="last").set_index("tick")["mark"].sort_index()
                  for s, g in marks.groupby("symbol")}
        moves = []
        for row in live.itertuples():
            price = prices[row.symbol]
            inside = row.tick + 6 <= price.index[-1]
            moves.append(row.side * np.sign(price.asof(row.tick + 6) - price.asof(row.tick)) if inside else 0)
        lines += ["", "## On the finale tape (Dec 3, 13:10 to 14:26 CT)", "",
                  "The table was learned from the simulated history only. The desk's child orders were often "
                  "split or cut short live, so we score against three definitions of what followed.", "",
                  "| What followed the tell | Table | Follow the tell's side | Tells scored |", "|---|---:|---:|---:|"]
        for name, actual in (("Large order, strict definition as above", live["order"]),
                             ("Desk's net trades 3 to 6 ticks later", live["flow"]),
                             ("Price change over 6 ticks", pd.Series(moves))):
            hit, error, n = rate(predicted, actual)
            side = rate(np.where(predicted != 0, 1, 0), actual)[0]
            lines.append(f"| {name} | {hit:.1%} ± {error:.1%} | {side:.1%} | {n} |")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n")
    print(OUT.read_text())


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
