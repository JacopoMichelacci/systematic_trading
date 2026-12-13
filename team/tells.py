"""Read the house desk's tells from the trade feed.

The desk sends a small order (8 shares or fewer), and about three ticks later it
often works a large one. The small order's side says nothing by itself. Its size,
together with whether it repeats the side of the desk's previous small order in
that stock, tells which way the large order will go.

TELL_TABLE was learned from training sessions 0-139 of the week 9 history by
scripts/w9_tells.py, which also scores it on sessions 140-199.
"""

from __future__ import annotations

DESK = "house_desk"
MAX_TELL = 8
# Prints of one exchange tick arrive together. Ticks were at least 1 s apart live.
SAME_TICK_SEC = 0.5

# size -> (meaning if it repeats the previous tell's side, meaning if it does not)
#   +1 the large order goes the tell's way, -1 the other way, 0 none is coming
TELL_TABLE: dict[int, tuple[int, int]] = {
    1: (+1, -1), 2: (-1, +1), 3: (0, +1), 4: (-1, 0),
    5: (0, -1), 6: (+1, 0), 7: (-1, +1), 8: (+1, -1),
}


class TellReader:
    """Turns desk prints into predictions. One print in, at most one call out."""

    def __init__(self) -> None:
        self.previous: dict[str, int] = {}              # symbol -> last tell's side
        self._open: dict[tuple[str, int], list] = {}    # (symbol, side) -> [time, shares]

    def on_print(self, symbol: str, buyer: str, seller: str, quantity: int, now: float) -> None:
        """Add one trade. The desk's fills in one tick are one order, so sum them."""
        if DESK not in (buyer, seller):
            return
        key = symbol, 1 if buyer == DESK else -1
        self._open.setdefault(key, [now, 0])[1] += quantity

    def calls(self, now: float) -> list[tuple[str, int]]:
        """(symbol, predicted side) for every tell whose tick has finished."""
        out = []
        for (symbol, side), (since, shares) in sorted(self._open.items(), key=lambda kv: kv[1][0]):
            if now - since < SAME_TICK_SEC:
                continue
            del self._open[symbol, side]
            if shares > MAX_TELL:
                continue                                # the desk working its order
            previous, self.previous[symbol] = self.previous.get(symbol), side
            if previous is not None:
                meaning = TELL_TABLE[shares][0 if side == previous else 1]
                if meaning:
                    out.append((symbol, meaning * side))
        return out
