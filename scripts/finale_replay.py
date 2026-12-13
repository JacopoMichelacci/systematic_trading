"""Replay the venue's finale recording: the market, the desk, and our own bot.

    PYTHONPATH=engine:. python scripts/finale_replay.py PART1.jsonl.gz PART2.jsonl.gz ...

Reads the recordings posted on Canvas (not committed: sessions/ is ignored) and
writes phase5/REPLAY.md. Our bot is the real MyTrader in finale mode, fed every
recorded book and event in order, with one decision every half second. An order
is filled at the recorded touch and charged the venue's 400 bp, so the replay
assumes our one share would not have moved the market.
"""

from __future__ import annotations

import bisect
import csv
import datetime
import gzip
import json
import logging
import os
import pathlib
import re
import sys
from collections import Counter, defaultdict
from types import SimpleNamespace

from shared.messages import BookSnapshot, TradeExecution

from team.finale import FinaleMarket, headline_side
from team.tells import DESK, MAX_TELL
from team.trader import TRADABLE, MyTrader

ROOT = pathlib.Path(__file__).resolve().parent.parent
CENTRAL = datetime.timezone(datetime.timedelta(hours=-6))
TEAM, TAKER_FEE = "butter_chicken_pasta", 0.04
CARRIED_STOCK, CASH = 235_815.0, 237_314.0      # trader_1 at connect, from its log
JOINED = "13:32:36"


def load(paths: list[str]) -> list[dict]:
    """All records of all parts in time order."""
    records = []
    for path in paths:
        with gzip.open(path, "rt") as lines:
            records += [json.loads(line) for line in lines if line.strip()]
    return sorted(records, key=lambda r: r["ts"])


def clock(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts, CENTRAL).strftime("%H:%M:%S")


class Marks:
    """The venue's reference price of each symbol at any tick."""

    def __init__(self, records: list[dict]) -> None:
        self.ticks, self.prices = defaultdict(list), defaultdict(list)
        for r in records:
            if r["msg"]["type"] == "book_snapshot":
                self.ticks[r["msg"]["symbol"]].append(r["tick"])
                self.prices[r["msg"]["symbol"]].append(r["msg"]["ref_price"])

    def move(self, symbol: str, start: int, end: int) -> float | None:
        """Return from tick `start` to tick `end`; None outside the recording."""
        ticks = self.ticks[symbol]
        if not ticks or start < ticks[0] or end > ticks[-1]:
            return None
        first, last = (self.prices[symbol][bisect.bisect_right(ticks, t) - 1] for t in (start, end))
        return last / first - 1


def tell_moments(records: list[dict]) -> list[SimpleNamespace]:
    """The desk's small orders, with the side of its net trades 3 to 6 ticks later.

    Tells with no later desk trades, or balanced ones, announce nothing and are
    left out. Prints of one tick and side are one order.
    """
    orders: dict[str, dict[tuple[int, int], int]] = defaultdict(lambda: defaultdict(int))
    seen: dict[tuple[str, int, int], float] = {}
    for r in records:
        m = r["msg"]
        if m["type"] == "trade_execution" and DESK in (m["buyer_id"], m["seller_id"]):
            side = 1 if m["buyer_id"] == DESK else -1
            orders[m["symbol"]][r["tick"], side] += m["quantity"]
            seen.setdefault((m["symbol"], r["tick"], side), r["ts"])
    out = []
    for symbol, desk in orders.items():
        for (tick, own), shares in desk.items():
            if shares <= MAX_TELL:
                after = sum(q * side for (t, side), q in desk.items() if tick + 3 <= t <= tick + 6)
                if after:
                    out.append(SimpleNamespace(symbol=symbol, tick=tick, ts=seen[symbol, tick, own],
                                               side=1 if after > 0 else -1))
    return out


def graded(orders, moments) -> tuple[int, int]:
    """(right, scored): our net orders from each tell to 5 ticks after it."""
    right = scored = 0
    for m in moments:
        net = sum(o.side for o in orders if o.symbol == m.symbol and o.ts > m.ts and o.tick <= m.tick + 5)
        if net:
            scored += 1
            right += net * m.side > 0
    return right, scored


def rate(hits: int, n: int) -> str:
    return f"{hits / n:.0%} ({hits} of {n})" if n else "no cases"


def news_section(records, marks: Marks) -> list[str]:
    labels = {}
    with open(ROOT / "phase5" / "headlines_labelled.csv", newline="") as handle:
        labels = {row["headline"]: row["direction"] for row in csv.DictReader(handle)}
    rows = ["| Time | Stock | Headline | Lexicon | 10 ticks | 60 ticks | 120 ticks |",
            "|---|---|---|---|---:|---:|---:|"]
    agree = Counter()
    for r in records:
        m = r["msg"]
        if m["type"] != "session_event" or m["event"] != "NEWS":
            continue
        symbol, headline = m["data"]["symbol"], m["data"]["headline"]
        moves = [marks.move(symbol, r["tick"], r["tick"] + h) for h in (10, 60, 120)]
        rows.append(f"| {clock(r['ts'])} | {symbol} | {headline} | {headline_side(headline) or 'none'} | "
                    + " | ".join("n/a" if x is None else f"{x * 1e4:+.0f} bp" for x in moves) + " |")
        label = labels.get(headline, "none")
        if label != "none" and moves[1]:
            agree["n"] += 1
            agree["yes"] += (moves[1] > 0) == (label == "buy")
    return [f"Of the directional headlines we saw live, the price 60 ticks later agreed with our hand "
            f"label in {agree['yes']} of {agree['n']} cases.", "", *rows]


def replay_bot(records, positions: dict[str, int], flags: tuple[str, ...]) -> list[SimpleNamespace]:
    """Every order the real finale bot sends on this tape."""
    os.environ["BCP_FINALE"] = "active"
    for flag in ("BCP_SESSION_CAPS", "BCP_TELL_MODEL"):
        os.environ[flag] = "1" if flag in flags else ""
    bot, now = MyTrader(), [0.0]
    bot._now, bot.finale_stop = (lambda: now[0]), pathlib.Path("/nonexistent")
    market, orders = FinaleMarket(bot._now), []
    account = SimpleNamespace(synced=True, teammates={}, cash=CASH, positions=dict(positions))
    account.net_worth = lambda _: CASH + sum(
        q * (market.mid_price(s) or 0.0) for s, q in positions.items())

    source = [""]                       # why the bot sent its latest order
    plain_sent = bot.finale._sent

    def noting_sent(signal, at, why):
        source[0] = why
        return plain_sent(signal, at, why)

    bot.finale._sent = noting_sent

    def decide(tick: int) -> None:
        order = bot.on_tick(market, account)
        if order is None:
            return
        sign = 1 if order.side == "buy" else -1
        account.positions[order.symbol] = account.positions.get(order.symbol, 0) + sign
        account.cash -= order.price * (sign + TAKER_FEE)
        orders.append(SimpleNamespace(tick=tick, ts=now[0], symbol=order.symbol, side=sign, price=order.price,
                                      news=source[0] == "NEWS"))

    due = 0.0
    for r in records:
        if clock(r["ts"]) < JOINED:
            continue
        now[0], m = r["ts"], r["msg"]
        if m["type"] == "book_snapshot":
            market.update_book(BookSnapshot(**m))
        elif m["type"] == "trade_execution":
            market.update_trade(TradeExecution(**m))
        elif m["type"] == "session_event" and m["event"] not in ("SESSION_OPEN", "SESSION_CLOSED"):
            bot.on_event(m["event"], m["message"], m["data"])
            if m["event"] == "NEWS":
                decide(r["tick"])
        if r["ts"] >= due:
            due = r["ts"] + 0.5
            decide(r["tick"])
    return orders


def bot_section(records, marks: Marks) -> list[str]:
    prices = {s: marks.prices[s][bisect.bisect_right(marks.ticks[s], 3165787) - 1] for s in TRADABLE}
    carried = {s: round(CARRIED_STOCK / len(TRADABLE) / p) for s, p in prices.items()}
    moments = [m for m in tell_moments(records) if m.tick >= 3165787]
    rows = ["We know how much stock `trader_1` held, not which: the replay spreads $235,815 equally over "
            "the ten equities. A tell is scored if the desk traded one way 3 to 6 ticks after it and our net "
            "orders from the tell to 5 ticks later took a side. This is our reading of the grading rule.", "",
            "| Starting book | Flags | Orders | On news | Tells traded the right way | Taker fees |",
            "|---|---|---:|---:|---:|---:|"]
    for name, book, flags in (
            ("Carried, as on Dec 3", carried, ()), ("Flat, as in our tests", {}, ()),
            ("Carried", carried, ("BCP_SESSION_CAPS",)),
            ("Carried", carried, ("BCP_SESSION_CAPS", "BCP_TELL_MODEL"))):
        orders = replay_bot(records, book, flags)
        rows.append(f"| {name} | {', '.join(f'`{f}`' for f in flags) or 'none, as run'} | {len(orders)} "
                    f"| {sum(o.news for o in orders)} | {rate(*graded(orders, moments))} "
                    f"| ${sum(o.price for o in orders) * TAKER_FEE:,.0f} |")
    return rows


def field_section(records) -> list[str]:
    stats = defaultdict(lambda: [0, 0.0, 0, 0.0])
    for r in records:
        m = r["msg"]
        if m["type"] != "trade_execution":
            continue
        for bot in (m["buyer_id"], m["seller_id"]):
            team = re.sub(r"_(trader|broker)(_.*)?$", "", bot)
            row, taker = stats[team], m["taker_id"] == bot
            row[0] += 1
            row[1] += m["price"] * m["quantity"]
            row[2] += taker
            row[3] += m["fee"] if taker else -m["maker_rebate"]
    rows = ["| Team | Trades | Notional | Share taking | Fees paid |", "|---|---:|---:|---:|---:|"]
    for team, (n, notional, taking, fees) in sorted(stats.items(), key=lambda kv: -kv[1][1]):
        rows.append(f"| {team} | {n:,} | ${notional:,.0f} | {taking / n:.0%} | ${fees:,.0f} |")
    ours = sum(n for team, (n, *_) in stats.items() if team == TEAM)
    return [f"Trades naming one of our seats: **{ours}**. Takers paid 400 bp. The maker rebate was "
            "negative, so makers paid 100 bp. Trades with the house desk were free on both sides.", "", *rows]


def main(paths: list[str]) -> None:
    logging.disable(logging.CRITICAL)
    records = load(paths)
    marks = Marks(records)
    body = ["# Finale replay from the venue's recording", "",
            f"Generated by `scripts/finale_replay.py`. The recording runs from {clock(records[0]['ts'])} to "
            f"{clock(records[-1]['ts'])} CT. The block ended at 16:00.",
            "", "## Who traded", "", *field_section(records),
            "", "## Our bot on the recorded market, from 13:32:36", "", *bot_section(records, marks),
            "", "## The news tape", "", *news_section(records, marks)]
    (ROOT / "phase5" / "REPLAY.md").write_text("\n".join(body) + "\n")
    print("\n".join(body))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
