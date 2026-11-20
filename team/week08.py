"""Week 8 link signals and routing across a seat's venue connections."""
import json
import logging
import math
import os
from pathlib import Path

from arena import Signal


LOGGER = logging.getLogger("team.trader")
# Leader -> follower, signed direction, lag in exchange ticks, abs(log return).
LINKS = {
    "AMD": ("GOOGL", 1, 6, 0.001380),
    "NFLX": ("AMZN", -1, 8, 0.000338),
    "MSFT": ("TSLA", -1, 4, 0.000243),
}
FOLLOWERS = {link[0] for link in LINKS.values()}
QUOTE_AGE = 1.25
ORDER_AGE = 1.0  # under the shortest four-tick (four-second) echo window


def best_venue(quotes, side):
    """Choose the best all-in executable touch among eligible venues."""
    if not quotes:
        return None
    sign = 1 if side == "buy" else -1
    return min(quotes, key=lambda quote: sign * quote[1] + quote[1] * quote[2])


class LinkRouter:
    """The house connection detects marks and assigns each signal once.

    Each venue process atomically publishes its own eligible quotes. Only the
    selected process reads the resulting order instruction for execution.
    """

    def __init__(self, directory, venue):
        self.directory = Path(directory)
        self.venue = venue
        self.marks = {}
        self.moves = {}
        self.outbox = {}
        self.seen = {}
        self.suppress_until = 0.0

    def clear(self):
        self.marks.clear()
        self.moves.clear()
        self.outbox.clear()
        self.seen.clear()
        (self.directory / f"quote-{self.venue}.json").unlink(missing_ok=True)
        (self.directory / f"order-{self.venue}.json").unlink(missing_ok=True)

    def observe(self, snapshot, now):
        symbol, mark = snapshot.symbol, snapshot.ref_price
        if self.venue != "house" or symbol not in LINKS or not math.isfinite(mark) or mark <= 0:
            return
        previous = self.marks.get(symbol)
        self.marks[symbol] = (mark, now)
        if previous is None or now - previous[1] > QUOTE_AGE or now < self.suppress_until:
            return
        follower, direction, lag, threshold = LINKS[symbol]
        change = math.log(mark / previous[0])
        if abs(change) >= threshold:
            side = "buy" if direction * change > 0 else "sell"
            self.moves[follower] = (symbol, side, lag, change, now)

    def _write(self, name, row):
        target = self.directory / name
        temporary = target.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps(row))
        temporary.replace(target)

    def step(self, now, quotes, fee):
        self._write(f"quote-{self.venue}.json", [now, fee, quotes])
        if self.venue == "house":
            grouped = {}
            for path in sorted(self.directory.glob("quote-*.json")):
                try:
                    updated, taker, book = json.loads(path.read_text())
                except FileNotFoundError:
                    continue  # venue just disconnected
                if taker is not None and now - updated <= QUOTE_AGE:
                    grouped[path.stem.removeprefix("quote-")] = (taker, book)
            for venue, batch in list(self.outbox.items()):
                pending = [row for row in batch if now - row[-1] < ORDER_AGE]
                if pending:
                    self.outbox[venue] = pending
                else:
                    del self.outbox[venue]
            for symbol, (leader, side, lag, change, trigger) in self.moves.items():
                if now - trigger >= ORDER_AGE:
                    continue
                eligible = []
                for venue, (taker, book) in grouped.items():
                    price = book.get(symbol, {}).get(side)
                    if price is not None:
                        eligible.append((venue, price, taker))
                best = best_venue(eligible, side)
                if best:
                    venue, price, _ = best
                    self.outbox.setdefault(venue, []).append(
                        [symbol, side, price, leader, lag, change, trigger]
                    )
            self.moves.clear()
            for venue, batch in self.outbox.items():
                self._write(f"order-{venue}.json", batch)
        path = self.directory / f"order-{self.venue}.json"
        try:
            batch = json.loads(path.read_text())
        except FileNotFoundError:
            return []
        fresh = []
        for row in batch:
            symbol, trigger = row[0], row[-1]
            if trigger > self.seen.get(symbol, 0) and now - trigger < ORDER_AGE:
                self.seen[symbol] = trigger
                fresh.append(row)
        return fresh


def to_signal(symbol, side, price):
    return Signal(symbol=symbol, side=side, price=price, quantity=1)
