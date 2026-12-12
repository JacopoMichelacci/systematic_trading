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

from shared.messages import BookSnapshot

from team.finale import FinaleMarket, headline_side
from team.trader import TRADABLE, MyTrader

ROOT = pathlib.Path(__file__).resolve().parent.parent
CENTRAL = datetime.timezone(datetime.timedelta(hours=-6))
DESK, TEAM, TAKER_FEE = "house_desk", "butter_chicken_pasta", 0.04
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


def desk_trades(records: list[dict]) -> list[SimpleNamespace]:
    """The desk's prints with direction, size and length of the one-way streak."""
    out, last = [], {}
    for r in records:
        m = r["msg"]
        if m["type"] != "trade_execution" or DESK not in (m["buyer_id"], m["seller_id"]):
            continue
        side = 1 if m["buyer_id"] == DESK else -1
        before = last.get(m["symbol"])
        run = before is not None and before.side == side and r["tick"] - before.tick <= 15
        print_ = SimpleNamespace(tick=r["tick"], symbol=m["symbol"], side=side, size=m["quantity"],
                                 streak=before.streak + 1 if run else 1)
        last[m["symbol"]] = print_
        out.append(print_)
    return out


def follow(prints, marks: Marks, rule, horizon: int) -> tuple[int, int]:
    """(hits, moments) of trading with the desk one tick after a print `rule`
    picks. A symbol is not re-entered until the previous horizon has ended."""
    hits = moments = 0
    busy: dict[str, int] = {}
    for p in prints:
        if not rule(p) or p.tick < busy.get(p.symbol, 0):
            continue
        move = marks.move(p.symbol, p.tick + 1, p.tick + 1 + horizon)
        if move:
            busy[p.symbol] = p.tick + horizon
            moments += 1
            hits += move * p.side > 0
    return hits, moments


def rate(hits: int, n: int) -> str:
    return f"{hits / n:.0%} ({hits} of {n})" if n else "no cases"


def desk_section(records, marks: Marks) -> list[str]:
    prints = desk_trades(records)
    middle = (prints[0].tick + prints[-1].tick) // 2
    halves = [p for p in prints if p.tick <= middle], [p for p in prints if p.tick > middle]
    rules = [("Every print", lambda p: True), ("Print of exactly 10 shares", lambda p: p.size == 10),
             ("First print of a streak, 8 shares or more", lambda p: p.streak == 1 and p.size >= 8),
             ("Print of 1 to 8 shares", lambda p: p.size <= 8),
             ("10th or later print of a one-way streak", lambda p: p.streak >= 10)]
    rows = [f"The desk traded under its own name, `{DESK}`: {len(prints):,} prints in this recording. "
            "We chose these rules after looking at the whole recording, so agreement between the two halves "
            "shows they are stable. It is not a clean out-of-sample test.", "",
            "| Follow the desk after | First half, 5 ticks | Second half, 5 ticks | Second half, 20 ticks |",
            "|---|---:|---:|---:|"]
    for name, rule in rules:
        cells = [rate(*follow(half, marks, rule, horizon))
                 for half, horizon in ((halves[0], 5), (halves[1], 5), (halves[1], 20))]
        rows.append(f"| {name} | " + " | ".join(cells) + " |")
    return rows + ["", "Below 50% means the price went against the desk. The venue has not published the "
                   "hidden rule, so this is our reading of the tape and not the official scoring."]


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


def replay_bot(records, positions: dict[str, int], session_caps: bool) -> list[SimpleNamespace]:
    """Every order the real finale bot sends on this tape."""
    os.environ["BCP_FINALE"] = "active"
    os.environ["BCP_SESSION_CAPS"] = "1" if session_caps else ""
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
        orders.append(SimpleNamespace(tick=tick, symbol=order.symbol, side=sign, price=order.price,
                                      news=source[0] == "NEWS"))

    due = 0.0
    for r in records:
        if clock(r["ts"]) < JOINED:
            continue
        now[0], m = r["ts"], r["msg"]
        if m["type"] == "book_snapshot":
            market.update_book(BookSnapshot(**m))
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
    rows = ["We know how much stock `trader_1` held, not which: the replay spreads $235,815 equally over "
            "the ten equities.", "",
            "| Starting book | Caps | Orders | On news | Book orders right after 5 ticks | Taker fees |",
            "|---|---|---:|---:|---:|---:|"]
    for name, book, flag in (("Carried, as on Dec 3", carried, False), ("Flat, as in our tests", {}, False),
                             ("Carried", carried, True)):
        orders = replay_bot(records, book, flag)
        moves = [(o, marks.move(o.symbol, o.tick + 1, o.tick + 6)) for o in orders if not o.news]
        moves = [(o, x) for o, x in moves if x]
        right = sum(x * o.side > 0 for o, x in moves)
        rows.append(f"| {name} | {'Session only' if flag else 'As run'} | {len(orders)} "
                    f"| {sum(o.news for o in orders)} | {rate(right, len(moves))} "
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
            "", "## The desk's tells", "", *desk_section(records, marks),
            "", "## The news tape", "", *news_section(records, marks)]
    (ROOT / "phase5" / "REPLAY.md").write_text("\n".join(body) + "\n")
    print("\n".join(body))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
